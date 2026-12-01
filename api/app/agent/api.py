"""WS2 routes. Mounted by app/main.py (WS3) with `app.include_router(ws2_router)`.

POST /api/v1/documents                          upload a circular (text), split into clauses → Document
GET  /api/v1/documents/{id}                     Document
POST /api/v1/documents/{id}/extract             model proposes rules → draft RuleSet (Job, result_ref = ruleset id)
GET  /api/v1/extractions/{ruleset_id}           the draft RuleSet with rejected proposals (for the review page)
POST /api/v1/alerts/{id}/investigate            agent investigation → Incident (Job, result_ref = incident id)
GET  /api/v1/incidents/{id}                     Incident with hypotheses, evidence, steps
POST /api/v1/incidents/{id}/confirm             a HUMAN confirms one hypothesis (the only way a cause is confirmed)
POST /api/v1/incidents/{id}/propose-test        incident → validated regression test (Job, result_ref = test id)
GET  /api/v1/incidents/{id}/proposed-test       ProposedTest (validation re-run, deterministic)
POST /api/v1/tests/{id}/approve                 a HUMAN approves the test into memory → TestCase

Like WS1's /rehearsals and WS4's /replay, the long calls run synchronously and return a `Job` in state
done/failed until they move to WS3's worker. With AEGIS_MOCK=1 unknown incident ids serve fixtures.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .. import llm
from ..memory import NotConfirmed, NotFound, StateError, get_store, propose_test, validate_test
from ..rehearsal.extract import Rejection, extract_rules, split_clauses
from ..schemas import Document, Incident, Job, JobState, ProposedTest, RuleSet, RuleStatus, TestCase
from ..settings import settings
from .orchestrator import Agent
from .tools import ScenarioSource

router = APIRouter(prefix="/api/v1", tags=["ws2"])
FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
_ROLE = r"^[a-z][a-z0-9_]{1,31}$"
_ID = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"
_REJECTED: dict[str, list[Rejection]] = {}  # ruleset id -> rejected proposals of that extraction (process memory)
_LOCK = threading.Lock()


def _fixture(name: str):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def _job(type_: str, ref: str | None, *, error: str | None = None) -> Job:
    return Job(job_id=f"JOB-{type_}-{ref or 'none'}", type=type_, state=JobState.failed if error else JobState.done,
               progress_bp=10000, attempts=1, worker="api-sync", result_ref=ref, error=error)


def _http(e: Exception) -> HTTPException:
    if isinstance(e, NotFound):
        return HTTPException(404, f"not found: {e}")
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(409, str(e))


# ---------------------------------------------------------------- documents & extraction


class DocumentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=_ID)
    title: str = Field(min_length=1, max_length=300)
    text: str = Field(min_length=1, max_length=200_000)


@router.post("/documents", response_model=Document, status_code=201)
def post_document(body: DocumentIn) -> Document:
    clauses = split_clauses(body.text)
    if not clauses:
        raise HTTPException(422, "no clauses found in text")
    doc = Document(id=body.id, title=body.title, sha256=hashlib.sha256(body.text.encode()).hexdigest(), clauses=clauses,
                   uploaded_at=datetime.now(UTC))
    get_store().save_document(doc, body.text)
    llm.write_audit(actor="system:documents", action="document.upload", object_ref=doc.id, detail={"clauses": len(clauses), "sha256": doc.sha256})
    return doc


@router.get("/documents/{doc_id}", response_model=Document)
def get_document(doc_id: str) -> Document:
    doc = get_store().get_document(doc_id)
    if doc is None and settings.mock:
        return Document.model_validate(_fixture("document"))
    if doc is None:
        raise HTTPException(404, f"document {doc_id} not found")
    return doc


@router.post("/documents/{doc_id}/extract", response_model=Job, status_code=201)
def post_extract(doc_id: str) -> Job:
    store = get_store()
    doc = store.get_document(doc_id)
    if doc is None:
        raise HTTPException(404, f"document {doc_id} not found")
    result = extract_rules(doc)
    version = store.next_ruleset_version(doc_id)
    rs = RuleSet(id=f"RS-{doc_id}-v{version}", document_id=doc_id, version=version, rules=result.rules)
    store.save_ruleset(rs)
    if result.clauses != doc.clauses:  # ambiguity found during extraction is kept on the document's clauses
        store.save_document(doc.model_copy(update={"clauses": result.clauses}), "")
    with _LOCK:
        _REJECTED[rs.id] = result.rejected
    llm.write_audit(actor="system:extract", action="rules.extract", object_ref=rs.id, detail={
        "document_id": doc_id, "rules": len(result.rules), "unresolved": sum(r.status == RuleStatus.unresolved for r in result.rules),
        "rejected": [{"clause_no": r.clause_no, "reason": r.reason} for r in result.rejected],
    })
    failed_all = not result.rules and any(r.reason == "llm_error" for r in result.rejected)
    return _job("extract", rs.id, error="model unavailable for every clause" if failed_all else None)


class ExtractionOut(BaseModel):
    ruleset: RuleSet
    rejected: list[dict]
    unresolved_clauses: list[str]


@router.get("/extractions/{ruleset_id}", response_model=ExtractionOut)
def get_extraction(ruleset_id: str) -> ExtractionOut:
    rs = get_store().get_ruleset(ruleset_id)
    if rs is None:
        raise HTTPException(404, f"ruleset {ruleset_id} not found")
    with _LOCK:
        rejected = [r.__dict__ for r in _REJECTED.get(ruleset_id, [])]
    unresolved = sorted({r.source.clause_no for r in rs.rules if r.status == RuleStatus.unresolved})
    return ExtractionOut(ruleset=rs, rejected=rejected, unresolved_clauses=unresolved)


# ---------------------------------------------------------------- investigation


def _source() -> ScenarioSource:
    store = get_store()
    try:
        return ScenarioSource(incidents_provider=store.confirmed_incidents, tests_provider=store.active_tests)
    except LookupError as e:
        raise HTTPException(409, str(e)) from e


@router.post("/alerts/{alert_id}/investigate", response_model=Job, status_code=201)
def post_investigate(alert_id: str) -> Job:
    if not re.match(r"^ALR-\d{1,8}$", alert_id):
        raise HTTPException(422, "alert id must look like ALR-0001")
    src = _source()
    if src.alert(alert_id) is None:
        raise HTTPException(404, f"alert {alert_id} not in the current replay")
    agent = Agent(src)
    inc = agent.investigate(alert_id)
    try:
        get_store().save_incident(inc, agent.evidence_rows)
    except StateError as e:
        raise _http(e) from e
    return _job("investigate", inc.incident_id)


@router.get("/incidents/{incident_id}", response_model=Incident)
def get_incident(incident_id: str) -> Incident:
    inc = get_store().get_incident(incident_id)
    if inc is None and settings.mock:
        return Incident.model_validate(_fixture("incident"))
    if inc is None:
        raise HTTPException(404, f"incident {incident_id} not found")
    return inc


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rank: int = Field(ge=1, le=3)
    by: str = Field(default="sales_expert", pattern=_ROLE, description="role of the human expert confirming")


@router.post("/incidents/{incident_id}/confirm", response_model=Incident)
def post_confirm(incident_id: str, body: ConfirmIn) -> Incident:
    try:
        return get_store().confirm(incident_id, body.rank, f"human:{body.by}")
    except (NotFound, StateError, PermissionError) as e:
        raise _http(e) from e


# ---------------------------------------------------------------- incident → test


def _rules():
    from ..rehearsal.ruleset_demo import demo_ruleset  # approved rules; DB rulesets once WS1 serves them

    return [r for r in demo_ruleset().rules if r.status == RuleStatus.approved]


@router.post("/incidents/{incident_id}/propose-test", response_model=Job, status_code=201)
def post_propose_test(incident_id: str) -> Job:
    store = get_store()
    inc = store.get_incident(incident_id)
    if inc is None:
        raise HTTPException(404, f"incident {incident_id} not found")
    try:
        out = propose_test(inc, _rules())
    except NotConfirmed as e:
        raise HTTPException(409, str(e)) from e
    llm.write_audit(actor="system:memory", action="test.propose", object_ref=incident_id, detail={
        "test_id": out.proposed.test.test_id if out.proposed else None, "rejected": out.rejected, "feedback": out.feedback[-3:],
    })
    if out.rejected or out.proposed is None:
        return _job("propose_test", None, error="no valid test after 2 repairs: " + (out.feedback[-1] if out.feedback else "model error"))
    store.save_test(out.proposed.test, out.proposed.validation.attempts)
    return _job("propose_test", out.proposed.test.test_id)


@router.get("/incidents/{incident_id}/proposed-test", response_model=ProposedTest)
def get_proposed_test(incident_id: str) -> ProposedTest:
    got = get_store().latest_test_for(incident_id)
    if got is None and settings.mock:
        return ProposedTest.model_validate(_fixture("proposed_test"))
    if got is None:
        raise HTTPException(404, f"no proposed test for {incident_id}")
    test, attempts = got
    validation, _ = validate_test(test, attempts=attempts)
    return ProposedTest(incident_id=incident_id, test=test, validation=validation)


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    by: str = Field(default="sales_expert", pattern=_ROLE)


@router.post("/tests/{test_id}/approve", response_model=TestCase)
def post_approve_test(test_id: str, body: ApproveIn) -> TestCase:
    store = get_store()
    got = store.get_test(test_id)
    if got is None:
        raise HTTPException(404, f"test {test_id} not found")
    validation, _ = validate_test(got[0], attempts=got[1])  # re-run: approval only of a test that is valid now
    try:
        return store.approve_test(test_id, f"human:{body.by}", valid=validation.valid)
    except (NotFound, StateError, PermissionError) as e:
        raise _http(e) from e
