"""Replay + detection (docs/PLAN.md «ماژول‌ها › پایش»).

1. Events are replayed in `ingested_at` order; tickets in `created_at` order. A window is closed
   only when the replay clock passes its end, so nothing is computed from the future.
2. Every event gets a deterministic check (WS1 oracle, `sim.oracle.EventOracle`).
3. Per metric (price, usage, payment, band) the mismatch rate of each 15-minute window is scored with
   robust z = (x - median) / (1.4826 * MAD) against the same hour of the previous 7 days.
4. An alert fires when z > 4 in 2 consecutive non-empty windows AND the episode (from its first
   anomalous window) has seen at least 100 checked events — cumulative, agreed with the WS4 owner,
   because a single 15-minute window rarely holds 100 events in the demo data.
   This is the statistical signal; the 100-event floor applies to it only.
5. Deterministic path: a mismatch against the oracle is proof, not a sample. When a metric collects
   `det_min_mismatches` (default 3) mismatches within the last `det_window_min` minutes (default 60,
   i.e. the closing window and the three before it), an alert fires at that window's close, with no
   baseline and no event floor. It re-arms after `episode_quiet_h` without a mismatch. Both knobs are
   settings (AEGIS_DET_MIN_MISMATCHES, AEGIS_DET_WINDOW_MIN), not constants.
6. Complaint clusters that grow suddenly raise their own signal; alerts that share a root are merged.

Money is int rials; impact = sum of |actual - expected| over mismatched events of the alert.
"""

from __future__ import annotations

import os
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from sim.oracle import EventOracle

from app import schemas

from .complaints import Cluster, ComplaintWatcher
from .ingest import Feed
from .oracle_stub import Check, Metric
from .reference import Reference

WINDOW_S = 900
PER_DAY = 86400 // WINDOW_S
METRICS: tuple[Metric, ...] = ("price", "usage", "payment", "band")
CHANNEL_FA = {"app": "اپلیکیشن", "ussd": "کد دستوری", "web": "سایت", "dealer": "نمایندگی"}


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, default))


@dataclass
class Params:
    # deterministic path (oracle mismatches): count and look-back, from settings
    det_min_mismatches: int = field(default_factory=lambda: _env_int("AEGIS_DET_MIN_MISMATCHES", 3))
    det_window_min: int = field(default_factory=lambda: _env_int("AEGIS_DET_WINDOW_MIN", 60))
    z_threshold: float = 4.0
    consecutive_windows: int = 2
    min_events: int = 100  # cumulative checked events since the episode's first anomalous window
    episode_quiet_h: int = 24  # an episode ends after this long without an anomalous window
    burst_gap_h: int = 24  # mismatches closer than this belong to the same burst (sets started_at)
    baseline_days: int = 7
    min_baseline_points: int = 8
    # scale floor when the baseline has no spread (MAD = 0, e.g. a clean system): 1 percentage point
    min_scale: float = 0.01
    merge_within_h: int = 24
    critical_impact_irr: int = 10_000_000
    critical_events: int = 500


@dataclass
class Mismatch:
    event: schemas.Event
    check: Check
    window: int


@dataclass
class Episode:
    start_window: int
    last_anomalous: int
    n: int = 0
    streak: int = 0
    max_z: float = 0.0
    fired: bool = False


@dataclass
class RawAlert:
    alert_id: str
    kind: str  # metric name or "complaints"
    started_at: datetime
    detected_at: datetime
    title: str
    trigger: str = "statistical"  # metric alerts: "statistical" (robust z) or "deterministic" (mismatch count)
    max_z: float | None = None
    windows: int | None = None
    campaign_id: str | None = None
    cluster: Cluster | None = None
    episode_start: int = 0  # metric alerts: first anomalous window
    growth: tuple[int, float] | None = None  # complaint alerts: (tickets in window, growth ratio)
    mismatches: list[Mismatch] = field(default_factory=list)
    merged: list[RawAlert] = field(default_factory=list)


@dataclass
class ReplayResult:
    clock: datetime | None
    events_checked: int
    alerts: list[schemas.Alert]
    clusters: list[schemas.ComplaintCluster]
    mismatches_by_alert: dict[str, list[Mismatch]]
    window_rates: dict[str, dict[int, tuple[int, int]]]  # metric -> window -> (n, mismatches)
    embedder: str


def _win(t: datetime) -> int:
    return int(t.timestamp()) // WINDOW_S


def _win_start(w: int) -> datetime:
    return datetime.fromtimestamp(w * WINDOW_S, UTC)


# Persian signal text for the UI (issue #23); the oracle's own notes are English and stay in the mismatch records
SIGNAL_FA: dict[str, str] = {
    "usage": "حجم کسرشده با «حجم × ضریب مصوب» نمی‌خواند",
    "price": "مبلغ فروش با قیمت مصوب کاتالوگ نمی‌خواند",
    "payment": "برای یک پرداخت بیش از یک بار مبلغ کسر شده",
    "band": "قیمت هر گیگ بسته خارج از بازه مصوب است",
}


class Detector:
    def __init__(self, ref: Reference, watcher: ComplaintWatcher, params: Params | None = None):
        self.ref = ref
        # WS1's oracle (sim/oracle.py); gives the same verdict as OracleStub on every generated event
        # (sim/tests/test_oracle_sut.py), so the stub stays only as that test's reference
        self.oracle = EventOracle(ref.price_at, ref.items, {sku: ref.first_purchase_bp.get(c, 0) for sku, c in ref.campaign_of.items()},
                                  {sid: s.rate_ratio for sid, s in ref.services.items()}, ref.band)
        self.watcher = watcher
        self.p = params or Params()
        self.counts: dict[Metric, dict[int, list[int]]] = {m: defaultdict(lambda: [0, 0]) for m in METRICS}
        self.mismatches: dict[Metric, list[Mismatch]] = {m: [] for m in METRICS}
        self.episodes: dict[Metric, Episode | None] = dict.fromkeys(METRICS)
        self.det_last: dict[Metric, int | None] = dict.fromkeys(METRICS)  # last mismatch window of a fired deterministic alert
        self.alerts: list[RawAlert] = []
        self.closed_upto: int | None = None  # all windows < closed_upto are evaluated
        self.events_checked = 0

    # ------------------------------------------------------------- stream
    def run(self, feed: Feed, until: datetime | None = None) -> datetime | None:
        events = [e for e in feed.events if until is None or e.ingested_at <= until]
        tickets = [t for t in feed.tickets if until is None or t.created_at <= until]
        stream = sorted([(e.ingested_at, 0, e.event_id, e) for e in events] + [(t.created_at, 1, t.ticket_id, t) for t in tickets],
                        key=lambda x: x[:3])
        pending_tickets: list[schemas.Ticket] = []
        clock = None
        for at, kind, _, rec in stream:
            w = _win(at)
            if self.closed_upto is None:
                self.closed_upto = w
            if w > self.closed_upto:
                self.watcher.add_batch(pending_tickets)
                pending_tickets = []
                self._close_until(w)
            clock = at
            if kind == 0:
                self._check(rec, w)
            else:
                pending_tickets.append(rec)
        self.watcher.add_batch(pending_tickets)
        if clock is not None:
            end = until or clock
            self._close_until(_win(end) + (1 if until is None else 0))
        return clock

    def _check(self, ev: schemas.Event, w: int) -> None:
        self.events_checked += 1
        for c in self.oracle.check(ev):
            if c.ok is None:
                continue
            cell = self.counts[c.metric][w]
            cell[0] += 1
            if not c.ok:
                cell[1] += 1
                self.mismatches[c.metric].append(Mismatch(ev, c, w))

    def _close_until(self, w_new: int) -> None:
        for w in range(self.closed_upto, w_new):
            end = _win_start(w + 1)
            for m in METRICS:
                self._evaluate(m, w, end)
            if w % 4 == 3:  # complaint growth is checked hourly
                for cluster, size, growth in self.watcher.evaluate(end):
                    self._complaint_alert(cluster, size, growth, end)
        self.closed_upto = max(self.closed_upto, w_new)

    # ------------------------------------------------------------- statistics
    def rate(self, m: Metric, w: int) -> float | None:
        cell = self.counts[m].get(w)
        return cell[1] / cell[0] if cell and cell[0] else None

    def robust_z(self, m: Metric, w: int) -> float | None:
        x = self.rate(m, w)
        if x is None:
            return None
        hour0 = w - w % 4
        base = [r for d in range(1, self.p.baseline_days + 1) for j in range(4)
                if (r := self.rate(m, hour0 - d * PER_DAY + j)) is not None]
        if len(base) < self.p.min_baseline_points:
            return None
        med = statistics.median(base)
        mad = statistics.median(abs(b - med) for b in base)
        return (x - med) / max(1.4826 * mad, self.p.min_scale)

    def _evaluate(self, m: Metric, w: int, end: datetime) -> None:
        self._evaluate_deterministic(m, w, end)
        self._evaluate_statistical(m, w, end)

    def _evaluate_deterministic(self, m: Metric, w: int, end: datetime) -> None:
        cell = self.counts[m].get(w)
        bad_now = cell[1] if cell else 0
        last = self.det_last[m]
        if last is not None:  # already alerted on this burst: extend it, or re-arm after a quiet period
            if bad_now:
                self.det_last[m] = w
            elif w - last > self.p.episode_quiet_h * 3600 // WINDOW_S:
                self.det_last[m] = None
            return
        if not bad_now:
            return
        span = max(1, self.p.det_window_min * 60 // WINDOW_S)
        bad = sum(c[1] for j in range(w - span + 1, w + 1) if (c := self.counts[m].get(j)))
        if bad < self.p.det_min_mismatches:
            return
        self.det_last[m] = w
        first = self._burst_start(m, w)
        if first is not None:
            self.alerts.append(RawAlert(alert_id=self._next_id(), kind=m, started_at=first.event.occurred_at, detected_at=end,
                                        title="", trigger="deterministic", episode_start=first.window))

    def _evaluate_statistical(self, m: Metric, w: int, end: datetime) -> None:
        ep = self.episodes[m]
        if ep and w - ep.last_anomalous > self.p.episode_quiet_h * 3600 // WINDOW_S:
            ep = self.episodes[m] = None
        z = self.robust_z(m, w)
        if z is None:  # empty window or no baseline yet: the streak neither grows nor breaks
            return
        if ep:
            ep.n += self.counts[m][w][0]
        if z <= self.p.z_threshold:
            if ep:
                ep.streak = 0
            return
        if ep is None:
            ep = self.episodes[m] = Episode(start_window=w, last_anomalous=w, n=self.counts[m][w][0])
        ep.last_anomalous = w
        ep.streak += 1
        ep.max_z = max(ep.max_z, z)
        if not ep.fired and ep.streak >= self.p.consecutive_windows and ep.n >= self.p.min_events:
            ep.fired = True
            self._metric_alert(m, ep, end)

    # ------------------------------------------------------------- alerts
    def _next_id(self) -> str:
        return f"ALR-{len(self.alerts) + 1:04d}"

    def _metric_alert(self, m: Metric, ep: Episode, detected_at: datetime) -> None:
        first = self._burst_start(m, ep.start_window)
        if first is None:
            return
        a = RawAlert(alert_id=self._next_id(), kind=m, started_at=first.event.occurred_at, detected_at=detected_at,
                     title="", max_z=ep.max_z, windows=ep.streak, episode_start=first.window)
        self.alerts.append(a)

    def _burst_start(self, m: Metric, episode_window: int) -> Mismatch | None:
        """First mismatch of the burst the episode belongs to: walk back while gaps stay < burst_gap_h."""
        mm = [x for x in self.mismatches[m] if x.window <= episode_window + self.p.consecutive_windows]
        if not mm:
            return None
        gap = timedelta(hours=self.p.burst_gap_h)
        first = mm[-1]
        for x in reversed(mm[:-1]):
            if first.event.occurred_at - x.event.occurred_at >= gap:
                break
            first = x
        return first

    def _complaint_alert(self, c: Cluster, size: int, growth: float, at: datetime) -> None:
        recent = [t for t in c.times if t > at - timedelta(hours=self.watcher.p.window_h)]
        camp = Counter(c.campaigns).most_common(1)
        self.alerts.append(RawAlert(alert_id=self._next_id(), kind="complaints", started_at=min(recent), detected_at=at,
                                    title="", campaign_id=camp[0][0] if camp else None, cluster=c, growth=(size, growth)))

    def _attach_mismatches(self) -> None:
        """Each metric alert owns the mismatches of its metric from its episode start on."""
        for a in self.alerts:
            if a.kind in METRICS:
                a.mismatches = [x for x in self.mismatches[a.kind] if x.window >= a.episode_start]

    def _merge(self) -> list[RawAlert]:
        """Merge same-root alerts: metric alerts on the same campaign that share the metric or start
        within 1 h of each other, and a
        complaint wave into the nearest metric alert that started within `merge_within_h` of it.
        (Campaign is not required for complaints: a usage fault spans every campaign.)"""
        within = timedelta(hours=self.p.merge_within_h)
        metric = sorted([a for a in self.alerts if a.kind in METRICS], key=lambda a: a.started_at)
        primary: list[RawAlert] = []
        for a in metric:
            host = next((p for p in primary if self._campaign(p) == self._campaign(a)
                         and (p.kind == a.kind or abs(p.started_at - a.started_at) <= timedelta(hours=1))), None)
            (host.merged.append(a) if host else primary.append(a))
        for c in sorted([a for a in self.alerts if a.kind == "complaints"], key=lambda a: a.started_at):
            near = [p for p in primary if p.kind in METRICS and abs(c.started_at - p.started_at) <= within]
            if near:
                min(near, key=lambda p: abs(c.started_at - p.started_at)).merged.append(c)
            else:
                primary.append(c)
        return sorted(primary, key=lambda a: a.detected_at)

    def _campaign(self, a: RawAlert) -> str | None:
        if a.kind == "complaints":
            return a.campaign_id
        camps = Counter(self.ref.campaign_of.get(x.event.sku or "") for x in a.mismatches)
        camps.pop(None, None)
        return camps.most_common(1)[0][0] if camps else None

    def _title(self, a: RawAlert) -> str:
        if a.kind == "complaints":
            return f"موج شکایت: «{self.watcher.label(a.cluster)}»"
        evs = [x.event for x in a.mismatches]
        if a.kind == "usage":
            svc = Counter(e.service_id for e in evs).most_common(1)[0][0]
            name = self.ref.services[svc].name_fa if svc in self.ref.services else "ترافیک عادی"
            return f"حجم کسرشده ترافیک «{name}» با ضریب مصوب نمی‌خواند"
        if a.kind == "price":
            ch = Counter(e.channel for e in evs).most_common(1)[0][0]
            return f"مبلغ فروش با قیمت مصوب کاتالوگ نمی‌خواند (بیشتر در کانال {CHANNEL_FA.get(ch, '—')})"
        if a.kind == "payment":
            return "برای یک پرداخت بیش از یک بار مبلغ کسر شده است"
        return "قیمت هر گیگ بسته خارج از بازه مصوب است"

    def _to_schema(self, a: RawAlert) -> schemas.Alert:
        group = [a, *a.merged]
        mm = list({id(x): x for g in group for x in g.mismatches}.values())  # merged alerts may share mismatches
        impact = sum(abs(x.check.delta_irr) for x in mm)
        affected = len({x.event.event_id for x in mm})
        signals = []
        for g in group:
            if g.kind in METRICS:
                signals.append(schemas.Signal(kind="deterministic",
                                              summary=f"{SIGNAL_FA[g.kind]} در {len(g.mismatches)} رخداد (کنترل قطعی با oracle)"))
                if g.trigger == "statistical":
                    signals.append(schemas.Signal(kind="statistical",
                                                  summary=f"نرخ مغایرت در پنجره‌های پیاپی غیرعادی است (robust z بیش از {self.p.z_threshold:g})",
                                                  robust_z=round(g.max_z, 2), windows=g.windows))
            else:
                size, growth = g.growth
                signals.append(schemas.Signal(kind="complaints",
                                              summary=f"خوشه «{self.watcher.label(g.cluster)}»: {size} تیکت در ۲۴ ساعت، {growth:.1f} برابر پایه"))
        is_metric = a.kind in METRICS
        severity = "critical" if (impact >= self.p.critical_impact_irr or affected >= self.p.critical_events) else (
            "medium" if is_metric else "low")
        return schemas.Alert(
            alert_id=a.alert_id, title=self._title(a), metric=f"mismatch_rate:{a.kind}" if is_metric else "complaint_cluster_growth",
            campaign_id=self._campaign(a), started_at=min(g.started_at for g in group),
            detected_at=min(g.detected_at for g in group), state=schemas.AlertState.open, severity=severity,
            impact_irr=impact if (is_metric and a.kind != "band") else None, affected_events=affected,
            signals=signals, merged_alert_ids=[g.alert_id for g in a.merged])

    def result(self, clock: datetime | None) -> ReplayResult:
        self._attach_mismatches()
        primary = self._merge()
        alerts = [self._to_schema(a) for a in primary]
        by_alert = {a.alert_id: list({id(x): x for g in (a, *a.merged) for x in g.mismatches}.values()) for a in primary}
        rates = {m: {w: (c[0], c[1]) for w, c in self.counts[m].items()} for m in METRICS}
        return ReplayResult(clock=clock, events_checked=self.events_checked, alerts=alerts, clusters=self.watcher.snapshot(),
                            mismatches_by_alert=by_alert, window_rates=rates, embedder=self.watcher.embedder_name)
