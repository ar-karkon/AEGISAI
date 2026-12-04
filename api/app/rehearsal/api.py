"""Rehearsal routes (WS1). Mounted by app/main.py (WS3).

POST /api/v1/rehearsals                  run a rehearsal; returns a Job (result_ref = rehearsal id)
GET  /api/v1/rehearsals/{id}/report      the RehearsalReport (409 while a queued run is not finished)
GET  /api/v1/rehearsals/{id}/results     every TestResult of the run, filterable by outcome / rule

Runs inline by default: ~1700 tests take about 0.1 s, far inside the proxy timeout. With the database
the result is stored (`rehearsals`, `test_runs`, audit) and the Job is written to `jobs`, so polling
GET /api/v1/jobs/{id} works the same for inline and queued runs. `"queue": true` hands the run to
WS3's worker (`rehearsal.run`); without a database it still runs inline.
With AEGIS_MOCK=1 an unknown report id serves contracts/fixtures/rehearsal_report_buggy.json.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict

from app.rules import DSLError
from app.schemas import FaultFamily, Job, RehearsalReport, RuleSet, SutVersion, TestOutcome, TestResult
from app.settings import settings

from . import service
from .ruleset_demo import DEMO_RULESET_ID
from .store import DbBackend, MemoryBackend, Running, get_backend, inline_job

router = APIRouter(prefix="/api/v1/rehearsals", tags=["rehearsal"])
_FIXTURE = Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "rehearsal_report_buggy.json"


class RehearsalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ruleset_id: str | None = DEMO_RULESET_ID
    ruleset: RuleSet | None = None  # inline ruleset wins over ruleset_id
    sut_version: SutVersion = SutVersion.buggy
    faults: list[FaultFamily] | None = None  # buggy only; None = all five switches
    queue: bool = False  # run on the worker instead of inside the request


@router.post("", response_model=Job, status_code=201)
def create_rehearsal(req: RehearsalRequest) -> Job:
    try:
        rs = service.resolve_ruleset(req.ruleset_id, req.ruleset)
        service.check_faults(req.sut_version, req.faults)
    except service.RulesetNotFound as e:
        raise HTTPException(404, f"قاعده‌نامه {e} پیدا نشد") from e
    except service.NothingApproved as e:
        raise HTTPException(409, str(e)) from e
    except (DSLError, ValueError) as e:
        raise HTTPException(422, str(e)) from e
    rid = service.new_id()
    faults = [f.value for f in req.faults] if req.faults is not None else None
    backend = get_backend()
    if req.queue and isinstance(backend, DbBackend):
        from app import worker

        backend.start(rid, rs, req.sut_version.value)
        job = worker.get_job(worker.enqueue_job("rehearsal.run", {"rehearsal_id": rid, "ruleset_id": rs.id,
                                                                  "sut_version": req.sut_version.value, "faults": faults}))
        assert job is not None
        return job
    job = inline_job(rid)
    service.execute(rid, rs, req.sut_version, faults, job=job)
    return job


def _report(rehearsal_id: str) -> RehearsalReport:
    try:
        report = get_backend().get_report(rehearsal_id)
    except Running as e:
        raise HTTPException(409, f"پیش‌آزمون {rehearsal_id} هنوز در حال اجراست") from e
    if report is None and settings.mock:  # AEGIS_MOCK=1: unknown ids serve the fixture (WS5)
        return RehearsalReport.model_validate(json.loads(_FIXTURE.read_text(encoding="utf-8")))
    if report is None:
        raise HTTPException(404, f"پیش‌آزمون {rehearsal_id} پیدا نشد")
    return report


@router.get("/{rehearsal_id}/report", response_model=RehearsalReport)
def get_report(rehearsal_id: str) -> RehearsalReport:
    return _report(rehearsal_id)


@router.get("/{rehearsal_id}/results", response_model=list[TestResult])
def get_results(rehearsal_id: str, outcome: TestOutcome | None = None, rule_id: str | None = None,
                limit: int = Query(200, ge=1, le=5000), offset: int = Query(0, ge=0)) -> list[TestResult]:
    _report(rehearsal_id)  # 404 / 409 first
    backend = get_backend()
    if isinstance(backend, MemoryBackend):
        rows = backend.results.get(rehearsal_id, [])
    else:
        from sqlalchemy import select

        from app import db, models

        T = models.TestRun
        with db.get_session() as s:
            rows = [r.to_schema() for r in s.scalars(select(T).where(T.rehearsal_id == rehearsal_id).order_by(T.id))]
    rows = [r for r in rows if (outcome is None or r.outcome == outcome) and (rule_id is None or r.rule_id == rule_id)]
    return rows[offset:offset + limit]
