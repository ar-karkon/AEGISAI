"""WS2 routes. Mounted by app/main.py (WS3) with `app.include_router(ws2_router)`.

POST /api/v1/documents                          upload a circular (text), split into clauses → Document
GET  /api/v1/documents/{id}                     Document
POST /api/v1/documents/{id}/extract             model proposes rules → draft RuleSet (Job; result_ref = ruleset id)
GET  /api/v1/extractions/{ruleset_id}           the draft RuleSet with rejected proposals (for the review page)
POST /api/v1/alerts/{id}/investigate            agent investigation → Incident (Job; result_ref = incident id)
GET  /api/v1/incidents/{id}                     Incident with hypotheses, evidence, steps
POST /api/v1/incidents/{id}/confirm             a HUMAN confirms one hypothesis (the only way a cause is confirmed)
POST /api/v1/incidents/{id}/propose-test        incident → validated regression test (Job; result_ref = test id)
GET  /api/v1/incidents/{id}/proposed-test       ProposedTest (validation re-run, deterministic)
POST /api/v1/tests/{id}/approve                 a HUMAN approves the test into memory → TestCase

Long calls (extract, investigate, propose-test): the request is checked at once (404/409/422), then
- with the database (production, `make up`): queued for WS3's worker (handlers in agent/jobs.py and
  memory/jobs.py); the answer is the queued `Job`, polled at GET /api/v1/jobs/{id};
- without a database (laptop, unit tests): run inline and answered as a finished `Job`.
With AEGIS_MOCK=1 unknown ids serve fixtures.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from .. import llm
from ..memory import DbStore, NotConfirmed, NotFound, StateError, get_store, validate_test
from ..rehearsal.extract import split_clauses
from ..schemas import Document, Incident, Job, JobState, ProposedTest, RuleSet, RuleStatus, TestCase
from ..settings import settings
from . import service

router = APIRouter(prefix="/api/v1", tags=["ws2"])
FIXTURES = Path(__file__).resolve().parents[3] / "contracts" / "fixtures"
_ROLE = r"^[a-z][a-z0-9_]{1,31}$"
_ID = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$"


def _fixture(name: str):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def _inline_job(type_: str, ref: str | None, *, error: str | None = None) -> Job:
    return Job(job_id=f"JOB-{type_}-{ref or 'none'}", type=type_, state=JobState.failed if error else JobState.done,
               progress_bp=10000, attempts=1, worker="api-inline", result_ref=ref, error=error)


def _queued() -> bool:
    """Use WS3's worker when the store is the database (a worker then shares it)."""
    return isinstance(get_store(), DbStore)


def _enqueue(type_: str, payload: dict) -> Job:
    from .. import worker

    job = worker.get_job(worker.enqueue_job(type_, payload))
    assert job is not None
    return job


def _http(e: Exception) -> HTTPException:
    if isinstance(e, NotFound):
        return HTTPException(404, f"پیدا نشد: {e}")
    if isinstance(e, PermissionError):
        return HTTPException(403, str(e))
    return HTTPException(409, str(e))  # wrong state, not confirmed, or no replay loaded (LookupError)


_EXPECTED = (NotFound, StateError, NotConfirmed, PermissionError, LookupError)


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
        raise HTTPException(422, "در متن هیچ بندی پیدا نشد؛ بندها باید شماره داشته باشند")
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
        raise HTTPException(404, f"بخشنامه {doc_id} پیدا نشد")
    return doc


@router.post("/documents/{doc_id}/extract", response_model=Job, status_code=201)
def post_extract(doc_id: str) -> Job:
    try:
        service.check_document(doc_id)
        if _queued():
            return _enqueue("document.extract", {"document_id": doc_id})
        done = service.run_extraction(doc_id)
    except _EXPECTED as e:
        raise _http(e) from e
    return _inline_job("extract", done.ruleset_id, error="model unavailable for every clause; nothing saved" if done.failed_all else None)


class ExtractionOut(BaseModel):
    ruleset: RuleSet
    rejected: list[dict]
    unresolved_clauses: list[str]


@router.get("/extractions/{ruleset_id}", response_model=ExtractionOut)
def get_extraction(ruleset_id: str) -> ExtractionOut:
    store = get_store()
    rs = store.get_ruleset(ruleset_id)
    if rs is None and settings.mock:  # like the other WS2 routes: an unknown id serves the fixture in mock mode
        rs = RuleSet.model_validate(_fixture("ruleset"))
    if rs is None:
        raise HTTPException(404, f"قاعده‌نامه {ruleset_id} پیدا نشد")
    detail = store.extraction_detail(ruleset_id) or {}
    unresolved = sorted({r.source.clause_no for r in rs.rules if r.status == RuleStatus.unresolved})
    return ExtractionOut(ruleset=rs, rejected=list(detail.get("rejected", [])), unresolved_clauses=unresolved)


# ---------------------------------------------------------------- investigation


@router.post("/alerts/{alert_id}/investigate", response_model=Job, status_code=201)
def post_investigate(alert_id: str) -> Job:
    if not re.match(r"^ALR-\d{1,8}$", alert_id):
        raise HTTPException(422, "شناسه هشدار باید به شکل ALR-0001 باشد")
    try:
        src = service.source_for_api()
        alert = service.check_investigation(src, alert_id)
        if _queued():
            dataset, clock = src.replay_key()
            return _enqueue("alert.investigate", {"alert_id": alert_id, "dataset": dataset, "until": clock.isoformat() if clock else None,
                                                  "fingerprint": service.alert_fingerprint(alert)})
        ref = service.run_investigation(src, alert_id)
    except _EXPECTED as e:
        raise _http(e) from e
    return _inline_job("investigate", ref)


@router.get("/incidents/{incident_id}", response_model=Incident)
def get_incident(incident_id: str) -> Incident:
    inc = get_store().get_incident(incident_id)
    if inc is None and settings.mock:
        return Incident.model_validate(_fixture("incident"))
    if inc is None:
        raise HTTPException(404, f"پرونده {incident_id} پیدا نشد")
    return inc


class ConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rank: int = Field(ge=1, le=3)
    by: str = Field(default="sales_expert", pattern=_ROLE, description="role of the human expert confirming")


@router.post("/incidents/{incident_id}/confirm", response_model=Incident)
def post_confirm(incident_id: str, body: ConfirmIn) -> Incident:
    try:
        return get_store().confirm(incident_id, body.rank, f"human:{body.by}")
    except _EXPECTED as e:
        raise _http(e) from e


# ---------------------------------------------------------------- incident → test


@router.post("/incidents/{incident_id}/propose-test", response_model=Job, status_code=201)
def post_propose_test(incident_id: str) -> Job:
    try:
        service.check_proposal(incident_id)
        if _queued():
            return _enqueue("incident.propose_test", {"incident_id": incident_id})
        done = service.run_proposal(incident_id)
    except _EXPECTED as e:
        raise _http(e) from e
    return _inline_job("propose_test", done.test_id, error=done.error)


@router.get("/incidents/{incident_id}/proposed-test", response_model=ProposedTest)
def get_proposed_test(incident_id: str) -> ProposedTest:
    got = get_store().latest_test_for(incident_id)
    if got is None and settings.mock:
        return ProposedTest.model_validate(_fixture("proposed_test"))
    if got is None:
        raise HTTPException(404, f"برای پرونده {incident_id} هنوز تستی پیشنهاد نشده است")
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
        raise HTTPException(404, f"تست {test_id} پیدا نشد")
    validation, _ = validate_test(got[0], attempts=got[1])  # re-run: approval only of a test that is valid now
    try:
        return store.approve_test(test_id, f"human:{body.by}", valid=validation.valid)
    except _EXPECTED as e:
        raise _http(e) from e
