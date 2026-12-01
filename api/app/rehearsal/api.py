"""Rehearsal routes (WS1). Mounted by app/main.py (WS3) with `app.include_router(rehearsal_router)`.

POST /api/v1/rehearsals                  run a rehearsal; returns a Job (state done, result_ref = rehearsal id)
GET  /api/v1/rehearsals/{id}/report      the RehearsalReport

Until WS3 delivers the jobs table and `enqueue_job()`, the run is synchronous (about 0.1 s for
~1700 tests) and reports are kept in process memory — same approach as WS4's /replay.
With AEGIS_MOCK=1 an unknown report id serves contracts/fixtures/rehearsal_report_buggy.json.
Rulesets: the demo ruleset by id, or a RuleSet object inline (only its approved rules run).
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from app.rules import DSLError, load_ruleset
from app.schemas import FaultFamily, Job, JobState, RehearsalReport, RuleSet, SutVersion
from app.settings import settings

from .ruleset_demo import DEMO_RULESET_ID, demo_ruleset
from .runner import run_rehearsal

router = APIRouter(prefix="/api/v1/rehearsals", tags=["rehearsal"])
_REPORTS: dict[str, RehearsalReport] = {}
_LOCK = threading.Lock()
_FIXTURE = Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "rehearsal_report_buggy.json"


class RehearsalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ruleset_id: str | None = DEMO_RULESET_ID
    ruleset: RuleSet | None = None  # inline ruleset wins over ruleset_id
    sut_version: SutVersion = SutVersion.buggy
    faults: list[FaultFamily] | None = None  # buggy only; None = all five switches


def _ruleset(req: RehearsalRequest) -> RuleSet:
    if req.ruleset is not None:
        try:
            return load_ruleset(req.ruleset)
        except DSLError as e:
            raise HTTPException(422, f"invalid ruleset: {e}") from e
    if req.ruleset_id == DEMO_RULESET_ID:
        return demo_ruleset()
    raise HTTPException(404, f"ruleset {req.ruleset_id} not found (only {DEMO_RULESET_ID} until the database lands)")


@router.post("", response_model=Job, status_code=201)
def create_rehearsal(req: RehearsalRequest) -> Job:
    rs = _ruleset(req)
    try:
        report = run_rehearsal(rs, req.sut_version, faults=req.faults)
    except ValueError as e:  # e.g. faults on a non-buggy version
        raise HTTPException(422, str(e)) from e
    with _LOCK:
        _REPORTS[report.rehearsal_id] = report
    return Job(job_id=f"JOB-{report.rehearsal_id}", type="rehearsal", state=JobState.done, progress_bp=10000, attempts=1,
               worker="api-sync", result_ref=report.rehearsal_id)


@router.get("/{rehearsal_id}/report", response_model=RehearsalReport)
def get_report(rehearsal_id: str) -> RehearsalReport:
    with _LOCK:
        report = _REPORTS.get(rehearsal_id)
    if report is None and settings.mock:  # AEGIS_MOCK=1: unknown ids serve the fixture, as before (WS5)
        return RehearsalReport.model_validate(json.loads(_FIXTURE.read_text(encoding="utf-8")))
    if report is None:
        raise HTTPException(404, f"rehearsal {rehearsal_id} not found")
    return report
