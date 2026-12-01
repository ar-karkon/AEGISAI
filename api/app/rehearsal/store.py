"""Where rehearsals live: WS3's `rehearsals` + `test_runs` tables, or process memory without Postgres.

`get_backend()` picks the database when it answers (`db.ping`), memory otherwise; tests choose with
`set_backend()`. Same pattern as WS2's app/memory/store.py.

Database rules
- A rehearsal row references its ruleset (FK). A ruleset that is not stored yet (the demo ruleset served
  from code, or one posted inline) is stored on first use. If its document row does not exist either,
  a placeholder document is created (title says so, empty text) — WS2's seeder or upload fills it later.
- Every TestResult of the run goes to `test_runs` (the agent's history and the UI drill-down). A retried
  job replaces the rows of its earlier attempt.
- Finishing writes one audit entry `rehearsal.done` in the same transaction.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from datetime import UTC, datetime
from typing import Protocol

from app.schemas import Job, JobState, RehearsalReport, RuleSet, TestResult

log = logging.getLogger("aegis.rehearsal")

PLACEHOLDER_TITLE = "{doc} — ثبت خودکار برای پیش‌آزمون؛ متن بخشنامه هنوز بارگذاری نشده"


class Running(Exception):
    """The rehearsal exists but has not finished (HTTP 409)."""


class Backend(Protocol):
    def get_ruleset(self, ruleset_id: str) -> RuleSet | None: ...
    def ensure_ruleset(self, rs: RuleSet) -> None: ...
    def start(self, rehearsal_id: str, rs: RuleSet, sut_version: str) -> None: ...
    def finish(self, report: RehearsalReport, results: list[TestResult], *, job: Job | None = None) -> None: ...
    def get_report(self, rehearsal_id: str) -> RehearsalReport | None: ...  # raises Running


class MemoryBackend:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.rulesets: dict[str, RuleSet] = {}
        self.reports: dict[str, RehearsalReport | None] = {}
        self.results: dict[str, list[TestResult]] = {}

    def get_ruleset(self, ruleset_id: str) -> RuleSet | None:
        with self._lock:
            return self.rulesets.get(ruleset_id)

    def ensure_ruleset(self, rs: RuleSet) -> None:
        with self._lock:
            self.rulesets.setdefault(rs.id, rs)

    def start(self, rehearsal_id: str, rs: RuleSet, sut_version: str) -> None:
        self.ensure_ruleset(rs)
        with self._lock:
            self.reports[rehearsal_id] = None

    def finish(self, report: RehearsalReport, results: list[TestResult], *, job: Job | None = None) -> None:
        with self._lock:
            self.reports[report.rehearsal_id] = report
            self.results[report.rehearsal_id] = list(results)

    def get_report(self, rehearsal_id: str) -> RehearsalReport | None:
        with self._lock:
            if rehearsal_id not in self.reports:
                return None
            rep = self.reports[rehearsal_id]
        if rep is None:
            raise Running(rehearsal_id)
        return rep


class DbBackend:
    def __init__(self) -> None:
        from app import audit, db, models

        self.audit, self.db, self.m = audit, db, models

    def get_ruleset(self, ruleset_id: str) -> RuleSet | None:
        with self.db.get_session() as s:
            row = s.get(self.m.RuleSet, ruleset_id)
            return row.to_schema() if row else None

    def _ensure(self, s, rs: RuleSet) -> None:
        m = self.m
        if s.get(m.RuleSet, rs.id) is not None:
            return
        if s.get(m.Document, rs.document_id) is None:
            s.add(m.Document(id=rs.document_id, title=PLACEHOLDER_TITLE.format(doc=rs.document_id),
                             sha256=hashlib.sha256(b"").hexdigest(), text=""))
            s.flush()
        s.add(m.RuleSet.from_schema(rs))
        s.flush()

    def ensure_ruleset(self, rs: RuleSet) -> None:
        with self.db.get_session() as s:
            self._ensure(s, rs)

    def start(self, rehearsal_id: str, rs: RuleSet, sut_version: str) -> None:
        with self.db.get_session() as s:
            self._ensure(s, rs)
            s.add(self.m.Rehearsal(rehearsal_id=rehearsal_id, ruleset_id=rs.id, sut_version=sut_version))

    def finish(self, report: RehearsalReport, results: list[TestResult], *, job: Job | None = None) -> None:
        from sqlalchemy import delete, insert

        m = self.m
        now = datetime.now(UTC)
        rid = report.rehearsal_id
        with self.db.get_session() as s:
            row = s.get(m.Rehearsal, rid, with_for_update=True)
            if row is None:
                raise LookupError(f"rehearsal {rid} was not started")
            row.readiness, row.report, row.finished_at = report.readiness.value, report.model_dump(mode="json"), now
            s.execute(delete(m.TestRun).where(m.TestRun.rehearsal_id == rid))
            if results:
                s.execute(insert(m.TestRun), [
                    {"rehearsal_id": rid, "test_id": r.test_id, "rule_id": r.rule_id, "sut_version": report.sut_version.value,
                     "outcome": r.outcome.value, "expected": r.expected, "actual": r.actual, "delta_irr": r.delta_irr,
                     "source": r.source.model_dump(mode="json") if r.source else None, "trace_id": r.trace_id}
                    for r in results])
            if job is not None:  # a run done inside the API request is still visible at GET /jobs/{id}
                s.add(m.JobRow(job_id=job.job_id, type=job.type, payload={"rehearsal_id": rid}, state=job.state.value,
                               progress_bp=job.progress_bp, attempts=job.attempts, worker=job.worker, result_ref=rid,
                               started_at=now, finished_at=now))
            self.audit.write("system:rehearsal", "rehearsal.done", rid,
                             {"ruleset_id": report.ruleset_id, "sut_version": report.sut_version.value,
                              "readiness": report.readiness.value, "counts": {k.value: v for k, v in report.counts.items()},
                              "memory_tests_run": report.memory_tests_run, "duration_ms": report.duration_ms}, session=s)

    def get_report(self, rehearsal_id: str) -> RehearsalReport | None:
        with self.db.get_session() as s:
            row = s.get(self.m.Rehearsal, rehearsal_id)
            if row is None:
                return None
            if row.report is None:
                raise Running(rehearsal_id)
            return RehearsalReport.model_validate(row.report)


_SEL: list[Backend] = []
_SEL_LOCK = threading.Lock()


def get_backend() -> Backend:
    with _SEL_LOCK:
        if not _SEL:
            try:
                from app import db

                db.ping()
                _SEL.append(DbBackend())
            except Exception as e:  # noqa: BLE001 - no database: keep working in memory
                log.warning("database unavailable (%s); rehearsals kept in process memory", type(e).__name__)
                _SEL.append(MemoryBackend())
        return _SEL[0]


def set_backend(backend: Backend | None) -> None:
    with _SEL_LOCK:
        _SEL.clear()
        if backend is not None:
            _SEL.append(backend)


def inline_job(rehearsal_id: str) -> Job:
    return Job(job_id=f"job_{rehearsal_id.lower().replace('-', '_')}", type="rehearsal.run", state=JobState.done,
               progress_bp=10000, attempts=1, worker="api-inline", result_ref=rehearsal_id)
