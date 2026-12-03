"""Monitor (WS4), deterministic path: a few oracle mismatches alert without a baseline or a 100-event floor.

Unit tests for both paths, and Hypothesis properties: clean traffic never alerts, and mismatches that
never reach the configured count inside the look-back never raise a deterministic alert.
"""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st

from app.immune.complaints import ComplaintWatcher, local_embed
from app.immune.detector import WINDOW_S, Detector, Params
from app.immune.ingest import Feed
from tests.test_immune import _ev, _ref

T0 = datetime(2026, 11, 1, tzinfo=UTC)


def _usage(i: int, at: datetime, bad: bool):
    # service M is rated 1/3: 30 MB used should charge 10 MB; charging all 30 is a mismatch
    return _ev(event_id=f"E{i:05d}", kind="usage", sku="S", service_id="M", volume_mb=30,
               charged_mb=30 if bad else 10, occurred_at=at, ingested_at=at)


def _run(offsets_bad: list[tuple[float, bool]], params: Params | None = None):
    events = sorted((_usage(i, T0 + timedelta(minutes=m), bad) for i, (m, bad) in enumerate(offsets_bad)),
                    key=lambda e: (e.ingested_at, e.event_id))
    det = Detector(_ref(), ComplaintWatcher(local_embed, "local"), params or Params())
    det.run(Feed(events=events))
    return det.result(None)


def test_defaults_come_from_settings(monkeypatch):
    assert (Params().det_min_mismatches, Params().det_window_min) == (3, 60)
    monkeypatch.setenv("AEGIS_DET_MIN_MISMATCHES", "5")
    monkeypatch.setenv("AEGIS_DET_WINDOW_MIN", "30")
    assert (Params().det_min_mismatches, Params().det_window_min) == (5, 30)


def test_three_mismatches_in_an_hour_alert_without_baseline_or_event_floor():
    # 6 events in total (far below min_events=100) and no 7-day baseline: only the deterministic path can fire
    r = _run([(0, False), (5, False), (10, True), (20, True), (40, True), (50, False)])
    assert len(r.alerts) == 1
    a = r.alerts[0]
    assert a.metric == "mismatch_rate:usage" and a.affected_events == 3
    assert [s.kind for s in a.signals] == ["deterministic"]
    assert a.started_at == T0 + timedelta(minutes=10)
    # fires when the window holding the 3rd mismatch closes, not later
    assert a.detected_at == datetime.fromtimestamp((int((T0 + timedelta(minutes=40)).timestamp()) // WINDOW_S + 1) * WINDOW_S, UTC)
    assert a.impact_irr == 3 * (20 * 100_000 // 1024)


def test_two_mismatches_do_not_alert():
    assert _run([(0, True), (10, True), (20, False)]).alerts == []


def test_mismatches_spread_beyond_the_lookback_do_not_alert():
    # one mismatch every 70 minutes: never 3 within 60 minutes
    assert _run([(70 * k, True) for k in range(6)]).alerts == []


def test_one_alert_per_burst_and_rearm_after_quiet_period():
    burst = [(m, True) for m in (0, 5, 10, 15, 20)]
    later = [(60 * 30 + m, True) for m in (0, 5, 10)]  # 30 h later, after episode_quiet_h = 24
    alerts = _run(burst + later).alerts
    # two deterministic alerts; same campaign and metric, so they are merged into one alert with both ids
    assert len(alerts) == 1 and len(alerts[0].merged_alert_ids) == 1
    assert len(_run(burst).alerts) == 1 and _run(burst).alerts[0].merged_alert_ids == []


def test_statistical_path_keeps_the_event_floor():
    # deterministic path switched off: the same burst stays silent (no baseline, n < min_events)
    off = replace(Params(), det_min_mismatches=10**9)
    assert _run([(m, True) for m in range(0, 60, 5)], off).alerts == []


@settings(max_examples=40, deadline=None)
@given(st.lists(st.floats(min_value=0, max_value=60 * 24 * 10, allow_nan=False), min_size=0, max_size=300))
def test_clean_traffic_never_alerts(minutes):
    assert _run([(m, False) for m in minutes]).alerts == []


@settings(max_examples=40, deadline=None)
@given(st.lists(st.integers(min_value=0, max_value=60 * 24 * 10), min_size=1, max_size=200), st.integers(min_value=2, max_value=6))
def test_below_count_in_every_lookback_never_alerts_deterministically(bad_minutes, k):
    p = replace(Params(), det_min_mismatches=k, min_events=10**9)  # statistical path off
    span = p.det_window_min * 60 // WINDOW_S
    wins = sorted(int((T0 + timedelta(minutes=m)).timestamp()) // WINDOW_S for m in bad_minutes)
    max_in_lookback = max(sum(1 for x in wins if w - span < x <= w) for w in wins)
    alerts = _run([(m, True) for m in bad_minutes], p).alerts
    assert bool(alerts) == (max_in_lookback >= k)
