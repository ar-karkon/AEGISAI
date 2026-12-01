"""Where WS2's objects live: documents, incidents (with evidence), incident tests. Owner: WS2.

Two backends with one interface:
- `DbStore`: WS3's tables (`documents`/`clauses`, `incidents`/`evidence`, `tests`) through
  `app.db.get_session()`; audit entries join the same transaction (`audit.write(session=...)`).
- `MemoryStore`: process memory, for development without Postgres and for unit tests.
`get_store()` picks the database when it answers, memory otherwise (logged once).

State rules enforced here, not in the routes, so every caller gets them:
- an incident is confirmed only by a human actor ("human:<role>"), once, and only to a rank that exists;
- a confirmed incident is never overwritten by a new investigation;
- a test is approved only by a human, only if its validation (re-run here, deterministic) is valid,
  and approving it moves the incident to `test_created`.
"""

from __future__ import annotations

import logging
import re
import threading
from datetime import UTC, datetime
from typing import Any, Protocol

from .. import llm
from ..schemas import Document, Incident, IncidentState, RuleSet, TestCase

log = logging.getLogger("aegis.memory")
_HUMAN = re.compile(r"^human:[\w.\-/]+$")


class StateError(Exception):
    """The request is not allowed in the object's current state (HTTP 409)."""


class NotFound(LookupError):
    """HTTP 404."""


def _check_human(actor: str) -> None:
    if not _HUMAN.match(actor):
        raise PermissionError(f"only a human may do this (actor must be human:<role>, got {actor!r})")


def _confirmable(inc: Incident, rank: int) -> None:
    if inc.state != IncidentState.investigating or inc.confirmed_rank is not None:
        raise StateError(f"{inc.incident_id} is {inc.state.value}; only an investigating incident can be confirmed")
    if rank not in {h.rank for h in inc.hypotheses}:
        raise StateError(f"{inc.incident_id} has no hypothesis with rank {rank}")


class Store(Protocol):
    def save_document(self, doc: Document, text: str) -> None: ...  # text "" keeps the stored text
    def get_document(self, doc_id: str) -> Document | None: ...
    def save_ruleset(self, rs: RuleSet) -> None: ...
    def get_ruleset(self, ruleset_id: str) -> RuleSet | None: ...
    def next_ruleset_version(self, document_id: str) -> int: ...
    def record_extraction(self, ruleset_id: str, detail: dict) -> None: ...  # audit "rules.extract" with rejections
    def extraction_detail(self, ruleset_id: str) -> dict | None: ...
    def save_incident(self, inc: Incident, payloads: dict[str, list[dict]] | None = None) -> Incident: ...
    def get_incident(self, incident_id: str) -> Incident | None: ...
    def confirmed_incidents(self) -> list[Incident]: ...
    def confirm(self, incident_id: str, rank: int, actor: str) -> Incident: ...
    def save_test(self, test: TestCase, attempts: int) -> None: ...
    def get_test(self, test_id: str) -> tuple[TestCase, int] | None: ...
    def latest_test_for(self, incident_id: str) -> tuple[TestCase, int] | None: ...
    def active_tests(self) -> list[TestCase]: ...
    def approve_test(self, test_id: str, actor: str, valid: bool) -> TestCase: ...


# ---------------------------------------------------------------- memory


class MemoryStore:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.documents: dict[str, tuple[Document, str]] = {}
        self.rulesets: dict[str, RuleSet] = {}
        self.extractions: dict[str, dict] = {}
        self.incidents: dict[str, Incident] = {}
        self.tests: dict[str, tuple[TestCase, int, int]] = {}  # test_id -> (test, attempts, insertion order)
        self._n = 0

    def save_document(self, doc: Document, text: str) -> None:
        with self._lock:
            old = self.documents.get(doc.id)
            self.documents[doc.id] = (doc.model_copy(deep=True), text or (old[1] if old else ""))

    def get_document(self, doc_id: str) -> Document | None:
        with self._lock:
            d = self.documents.get(doc_id)
            return d[0].model_copy(deep=True) if d else None

    def save_ruleset(self, rs: RuleSet) -> None:
        with self._lock:
            if rs.id in self.rulesets and self.rulesets[rs.id].locked:
                raise StateError(f"{rs.id} is locked")
            self.rulesets[rs.id] = rs.model_copy(deep=True)

    def get_ruleset(self, ruleset_id: str) -> RuleSet | None:
        with self._lock:
            r = self.rulesets.get(ruleset_id)
            return r.model_copy(deep=True) if r else None

    def next_ruleset_version(self, document_id: str) -> int:
        with self._lock:
            return 1 + max((r.version for r in self.rulesets.values() if r.document_id == document_id), default=0)

    def record_extraction(self, ruleset_id: str, detail: dict) -> None:
        with self._lock:
            self.extractions[ruleset_id] = dict(detail)
        llm.write_audit(actor="system:extract", action="rules.extract", object_ref=ruleset_id, detail=detail)

    def extraction_detail(self, ruleset_id: str) -> dict | None:
        with self._lock:
            d = self.extractions.get(ruleset_id)
            return dict(d) if d else None

    def save_incident(self, inc: Incident, payloads: dict[str, list[dict]] | None = None) -> Incident:
        with self._lock:
            old = self.incidents.get(inc.incident_id)
            if old is not None and old.state != IncidentState.investigating:
                raise StateError(f"{inc.incident_id} is already {old.state.value}; not overwritten")
            self.incidents[inc.incident_id] = inc.model_copy(deep=True)
            return inc

    def get_incident(self, incident_id: str) -> Incident | None:
        with self._lock:
            i = self.incidents.get(incident_id)
            return i.model_copy(deep=True) if i else None

    def confirmed_incidents(self) -> list[Incident]:
        with self._lock:
            return [i.model_copy(deep=True) for i in self.incidents.values() if i.confirmed_rank is not None]

    def confirm(self, incident_id: str, rank: int, actor: str) -> Incident:
        _check_human(actor)
        with self._lock:
            inc = self.incidents.get(incident_id)
            if inc is None:
                raise NotFound(incident_id)
            _confirmable(inc, rank)
            inc = inc.model_copy(update={"state": IncidentState.cause_confirmed, "confirmed_rank": rank, "confirmed_by": actor})
            self.incidents[incident_id] = inc
        llm.write_audit(actor=actor, action="incident.confirm", object_ref=incident_id, detail={"rank": rank})
        return inc.model_copy(deep=True)

    def save_test(self, test: TestCase, attempts: int) -> None:
        with self._lock:
            self._n += 1
            self.tests[test.test_id] = (test.model_copy(deep=True), attempts, self._n)

    def get_test(self, test_id: str) -> tuple[TestCase, int] | None:
        with self._lock:
            t = self.tests.get(test_id)
            return (t[0].model_copy(deep=True), t[1]) if t else None

    def latest_test_for(self, incident_id: str) -> tuple[TestCase, int] | None:
        with self._lock:
            mine = [t for t in self.tests.values() if t[0].origin == "incident" and t[0].origin_ref == incident_id]
            if not mine:
                return None
            t = max(mine, key=lambda x: x[2])
            return t[0].model_copy(deep=True), t[1]

    def active_tests(self) -> list[TestCase]:
        with self._lock:
            return [t[0].model_copy(deep=True) for t in self.tests.values() if t[0].status == "active"]

    def approve_test(self, test_id: str, actor: str, valid: bool) -> TestCase:
        _check_human(actor)
        with self._lock:
            got = self.tests.get(test_id)
            if got is None:
                raise NotFound(test_id)
            test, attempts, n = got
            _approvable(test, valid)
            inc = self.incidents.get(test.origin_ref)
            test = test.model_copy(update={"status": "active", "approved_by": actor})
            self.tests[test_id] = (test, attempts, n)
            if inc is not None:
                self.incidents[inc.incident_id] = inc.model_copy(update={"state": IncidentState.test_created})
        llm.write_audit(actor=actor, action="test.approve", object_ref=test_id, detail={"incident_id": test.origin_ref})
        return test.model_copy(deep=True)


def _approvable(test: TestCase, valid: bool) -> None:
    if test.status != "draft":
        raise StateError(f"{test.test_id} is {test.status}; only a draft test can be approved")
    if not valid:
        raise StateError(f"{test.test_id} does not fail on buggy and pass on fixed and normal; not approved")


# ---------------------------------------------------------------- database


class DbStore:
    """WS3 tables. `attempts` of a proposed test is kept in its scope under `validation_attempts`."""

    def __init__(self) -> None:
        from .. import audit, db, models

        self.audit, self.db, self.m = audit, db, models

    def save_document(self, doc: Document, text: str) -> None:
        m = self.m
        with self.db.get_session() as s:
            row = s.get(m.Document, doc.id)
            if row is not None:
                text = text or row.text  # empty text = keep the stored one (clauses updated only)
                s.delete(row)
                s.flush()
            s.add(m.Document(id=doc.id, title=doc.title, sha256=doc.sha256, text=text, uploaded_at=doc.uploaded_at,
                             clauses=[m.Clause(no=c.no, text=c.text, start_offset=c.start_offset, end_offset=c.end_offset,
                                               ambiguous_terms=list(c.ambiguous_terms)) for c in doc.clauses]))

    def get_document(self, doc_id: str) -> Document | None:
        with self.db.get_session() as s:
            row = s.get(self.m.Document, doc_id)
            if row is None:
                return None
            return Document.model_validate({
                "id": row.id, "title": row.title, "sha256": row.sha256, "uploaded_at": row.uploaded_at,
                "clauses": [{"no": c.no, "text": c.text, "start_offset": c.start_offset, "end_offset": c.end_offset,
                             "ambiguous_terms": c.ambiguous_terms or []} for c in row.clauses],
            })

    def save_ruleset(self, rs: RuleSet) -> None:
        m = self.m
        with self.db.get_session() as s:
            row = s.get(m.RuleSet, rs.id, with_for_update=True)
            if row is not None and row.locked:
                raise StateError(f"{rs.id} is locked")
            if row is not None:
                s.delete(row)
                s.flush()
            s.add(m.RuleSet(id=rs.id, document_id=rs.document_id, version=rs.version, locked=rs.locked, locked_by=rs.locked_by,
                            locked_at=rs.locked_at, rules=[m.Rule.from_schema(rs.id, r) for r in rs.rules]))

    def get_ruleset(self, ruleset_id: str) -> RuleSet | None:
        with self.db.get_session() as s:
            row = s.get(self.m.RuleSet, ruleset_id)
            if row is None:
                return None
            return RuleSet(id=row.id, document_id=row.document_id, version=row.version, rules=[r.to_schema() for r in row.rules],
                           locked=row.locked, locked_by=row.locked_by, locked_at=row.locked_at)

    def next_ruleset_version(self, document_id: str) -> int:
        from sqlalchemy import func, select

        with self.db.get_session() as s:
            return 1 + (s.scalar(select(func.max(self.m.RuleSet.version)).where(self.m.RuleSet.document_id == document_id)) or 0)

    def record_extraction(self, ruleset_id: str, detail: dict) -> None:
        self.audit.write(actor="system:extract", action="rules.extract", object_ref=ruleset_id, detail=detail)

    def extraction_detail(self, ruleset_id: str) -> dict | None:
        got = self.audit.recent(limit=1, action="rules.extract", object_ref=ruleset_id)
        return dict(got[0].detail) if got else None

    def save_incident(self, inc: Incident, payloads: dict[str, list[dict]] | None = None) -> Incident:
        m = self.m
        payloads = payloads or {}
        with self.db.get_session() as s:
            row = s.get(m.Incident, inc.incident_id, with_for_update=True)
            if row is not None and row.state != IncidentState.investigating.value:
                raise StateError(f"{inc.incident_id} is already {row.state}; not overwritten")
            if row is not None:
                s.delete(row)
                s.flush()
            s.add(m.Incident(
                incident_id=inc.incident_id, alert_id=inc.alert_id, state=inc.state.value,
                hypotheses=[h.model_dump(mode="json") for h in inc.hypotheses], steps=[st.model_dump(mode="json") for st in inc.steps],
                tool_calls_used=inc.tool_calls_used, tool_calls_budget=inc.tool_calls_budget,
                dropped_unsupported_claims=inc.dropped_unsupported_claims,
                evidence=[m.EvidenceRow(evidence_id=e.evidence_id, tool=e.tool, summary=e.summary, rows=e.rows,
                                        payload=payloads.get(e.evidence_id)) for e in inc.evidence],
            ))
        return inc

    def get_incident(self, incident_id: str) -> Incident | None:
        with self.db.get_session() as s:
            row = s.get(self.m.Incident, incident_id)
            return row.to_schema() if row else None

    def confirmed_incidents(self) -> list[Incident]:
        from sqlalchemy import select

        with self.db.get_session() as s:
            return [r.to_schema() for r in s.scalars(select(self.m.Incident).where(self.m.Incident.confirmed_rank.is_not(None)))]

    def confirm(self, incident_id: str, rank: int, actor: str) -> Incident:
        _check_human(actor)
        with self.db.get_session() as s:
            row = s.get(self.m.Incident, incident_id, with_for_update=True)
            if row is None:
                raise NotFound(incident_id)
            inc = row.to_schema()
            _confirmable(inc, rank)
            row.state, row.confirmed_rank, row.confirmed_by = IncidentState.cause_confirmed.value, rank, actor
            row.confirmed_at = datetime.now(UTC)
            row.confirmed_cause = next(h.cause for h in inc.hypotheses if h.rank == rank)
            self.audit.write(actor=actor, action="incident.confirm", object_ref=incident_id, detail={"rank": rank}, session=s)
            s.flush()
            return row.to_schema()

    def save_test(self, test: TestCase, attempts: int) -> None:
        row = self.m.Test.from_schema(test)
        row.scope = {**test.scope, "validation_attempts": attempts}
        with self.db.get_session() as s:
            s.merge(row)

    def _unpack(self, row: Any) -> tuple[TestCase, int]:
        t = row.to_schema()
        scope = dict(t.scope)
        attempts = int(scope.pop("validation_attempts", 1))
        return t.model_copy(update={"scope": scope}), attempts

    def get_test(self, test_id: str) -> tuple[TestCase, int] | None:
        with self.db.get_session() as s:
            row = s.get(self.m.Test, test_id)
            return self._unpack(row) if row else None

    def latest_test_for(self, incident_id: str) -> tuple[TestCase, int] | None:
        from sqlalchemy import select

        T = self.m.Test
        with self.db.get_session() as s:
            row = s.scalars(select(T).where(T.origin == "incident", T.origin_ref == incident_id)
                            .order_by(T.created_at.desc(), T.test_id.desc()).limit(1)).first()
            return self._unpack(row) if row else None

    def active_tests(self) -> list[TestCase]:
        from sqlalchemy import select

        T = self.m.Test
        with self.db.get_session() as s:
            return [self._unpack(r)[0] for r in s.scalars(select(T).where(T.status == "active", T.origin == "incident"))]

    def approve_test(self, test_id: str, actor: str, valid: bool) -> TestCase:
        _check_human(actor)
        with self.db.get_session() as s:
            row = s.get(self.m.Test, test_id, with_for_update=True)
            if row is None:
                raise NotFound(test_id)
            test, _ = self._unpack(row)
            _approvable(test, valid)
            row.status, row.approved_by, row.approved_at = "active", actor, datetime.now(UTC)
            inc = s.get(self.m.Incident, test.origin_ref, with_for_update=True)
            if inc is not None:
                inc.state = IncidentState.test_created.value
            self.audit.write(actor=actor, action="test.approve", object_ref=test_id, detail={"incident_id": test.origin_ref}, session=s)
            s.flush()
            return self._unpack(row)[0]


# ---------------------------------------------------------------- selection

_STORE: list[Store] = []
_SEL_LOCK = threading.Lock()


def get_store() -> Store:
    with _SEL_LOCK:
        if not _STORE:
            try:
                from .. import db

                db.ping()
                _STORE.append(DbStore())
            except Exception as e:  # noqa: BLE001 - no database: keep working in memory
                log.warning("database unavailable (%s); WS2 store in process memory", type(e).__name__)
                _STORE.append(MemoryStore())
        return _STORE[0]


def set_store(store: Store | None) -> None:
    """Tests and the demo reset choose the backend explicitly."""
    with _SEL_LOCK:
        _STORE.clear()
        if store is not None:
            _STORE.append(store)

