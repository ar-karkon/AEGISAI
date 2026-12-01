"""Read-only data access for the agent's tools. Owner: WS2.

TEMPORARY layer (docs/TEAM.md «وابستگی‌ها»): until WS3/WS4 fill the `events`, `tickets`, `alerts`
tables, the tools read what the monitor already serves — the replay result in
`app.immune.service` — and the scenario's published reference files. When the tables are filled,
a DB-backed class with the same methods replaces `ScenarioSource`; the tools do not change.

What this layer may open is an explicit allow-list of file names inside the scenario directory.
It never opens the bench answer key (one level up), hidden fault records
(`data/generated/faults_hidden/`), the blind set, or `manifest.json`.
Every accessor returns copies or immutable contract models; nothing here writes anywhere.
"""

from __future__ import annotations

import bisect
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from functools import cached_property
from pathlib import Path

from ...immune import service
from ...immune.detector import Mismatch, ReplayResult
from ...immune.ingest import Feed, load_feed, read_jsonl
from ...immune.reference import Reference, load_reference
from ...schemas import Alert, CatalogItem, DomesticService, Event, Incident, Rule, RuleStatus, SutVersion, TestCase, Ticket

ALLOWED_FILES = frozenset(
    {"events.jsonl", "tickets.jsonl", "catalog.jsonl", "catalog_changes.jsonl", "domestic_services.jsonl", "tariff_bands.jsonl", "campaigns.json"}
)


def _default_rules() -> list[Rule]:
    """Approved rules. Stand-in: WS1's demo RuleSet until approved RuleSets live in the DB (WS3)."""
    from ...rehearsal.ruleset_demo import demo_ruleset

    return [r for r in demo_ruleset().rules if r.status == RuleStatus.approved]


@dataclass
class ScenarioSource:
    """One investigation's view of the world. `dataset` like "demo/F2"; default: what the monitor serves."""

    dataset: str | None = None
    result: ReplayResult | None = None
    running_sut_version: SutVersion | None = None  # unknown unless the deployment says so
    rules_provider: Callable[[], list[Rule]] = _default_rules
    incidents_provider: Callable[[], list[Incident]] = list  # confirmed incidents (memory, WS2)
    tests_provider: Callable[[], list[TestCase]] = list  # active tests from memory
    _opened: list[str] = field(default_factory=list, repr=False)  # audit of file names read (tests check it)

    def __post_init__(self) -> None:
        if self.dataset is None:
            self.dataset = service.current_dataset()
        if self.result is None and self.dataset == service.current_dataset():
            self.result = service.current()
        if self.dataset is None or self.result is None:
            raise LookupError("no replay loaded: POST /api/v1/replay first")

    @classmethod
    def replayed(cls, dataset: str, until: datetime | None, **kw) -> ScenarioSource:
        """Re-run the monitor's replay in this process without touching the served state (the worker has
        no API memory). Deterministic: same files + same `until` give the same alerts."""
        result, _, _ = service.replay(dataset, until, store=False)
        return cls(dataset=dataset, result=result, **kw)

    def replay_key(self) -> tuple[str, datetime | None]:
        """(dataset, replay clock): enough for `replayed()` to rebuild exactly this view."""
        return self.dataset, self.result.clock  # type: ignore[return-value,union-attr]

    # ------------------------------------------------------------- files
    @cached_property
    def path(self) -> Path:
        return service.resolve_dataset(self.dataset)  # type: ignore[arg-type]

    def _file(self, name: str) -> Path:
        if name not in ALLOWED_FILES:
            raise PermissionError(f"agent data layer may not open {name}")
        self._opened.append(name)
        return self.path / name

    @cached_property
    def _feed(self) -> Feed:
        self._file("events.jsonl")
        self._file("tickets.jsonl")
        return load_feed(self.path)

    @cached_property
    def reference(self) -> Reference:
        for n in ("catalog.jsonl", "catalog_changes.jsonl", "domestic_services.jsonl", "tariff_bands.jsonl", "campaigns.json"):
            self._file(n)
        return load_reference(self.path)

    @cached_property
    def catalog_change_rows(self) -> list[dict]:
        return read_jsonl(self._file("catalog_changes.jsonl"))

    # ------------------------------------------------------------- events
    @cached_property
    def events(self) -> list[Event]:
        return sorted(self._feed.events, key=lambda e: (e.occurred_at, e.event_id))

    @cached_property
    def _event_times(self) -> list[datetime]:
        return [e.occurred_at for e in self.events]

    @cached_property
    def events_by_id(self) -> dict[str, Event]:
        return {e.event_id: e for e in self.events}

    def events_between(self, start: datetime | None, end: datetime | None) -> Sequence[Event]:
        lo = 0 if start is None else bisect.bisect_left(self._event_times, start)
        hi = len(self.events) if end is None else bisect.bisect_right(self._event_times, end)
        return self.events[lo:hi]

    @cached_property
    def first_seen_service(self) -> dict[str, datetime]:
        seen: dict[str, datetime] = {}
        for e in self.events:
            if e.service_id and e.service_id not in seen:
                seen[e.service_id] = e.occurred_at
        return seen

    @property
    def tickets(self) -> list[Ticket]:
        return list(self._feed.tickets)

    # ------------------------------------------------------------- monitor output
    def alerts(self) -> list[Alert]:
        return [a.model_copy(deep=True) for a in self.result.alerts]  # type: ignore[union-attr]

    def alert(self, alert_id: str) -> Alert | None:
        return next((a for a in self.alerts() if a.alert_id == alert_id), None)

    def mismatches(self, alert_id: str | None = None) -> list[Mismatch]:
        by_alert = self.result.mismatches_by_alert  # type: ignore[union-attr]
        if alert_id is not None:
            return list(by_alert.get(alert_id, []))
        seen: dict[str, Mismatch] = {}
        for ms in by_alert.values():
            for m in ms:
                seen.setdefault(m.event.event_id, m)
        return list(seen.values())

    @cached_property
    def mismatch_by_event(self) -> dict[str, Mismatch]:
        return {m.event.event_id: m for m in self.mismatches()}

    def window_rates(self, metric: str) -> dict[int, tuple[int, int]]:
        return dict(self.result.window_rates.get(metric, {}))  # type: ignore[union-attr]

    # ------------------------------------------------------------- reference
    def catalog_item(self, sku: str, at: datetime) -> tuple[CatalogItem, int | None] | None:
        it = self.reference.items.get(sku)
        return (it.model_copy(), self.reference.price_at(sku, at)) if it else None

    def domestic_service(self, service_id: str) -> DomesticService | None:
        s = self.reference.services.get(service_id)
        return s.model_copy() if s else None

    def rules(self) -> list[Rule]:
        return [r.model_copy(deep=True) for r in self.rules_provider()]

    def incidents(self) -> list[Incident]:
        return [i.model_copy(deep=True) for i in self.incidents_provider()]

    def tests(self) -> list[TestCase]:
        return [t.model_copy(deep=True) for t in self.tests_provider()]
