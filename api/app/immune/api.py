"""HTTP routes of the monitor: POST /replay, GET /alerts, GET /complaint-clusters, GET /monitor/series."""

from __future__ import annotations

import hashlib
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from app import schemas
from app.settings import settings

from . import service

router = APIRouter(prefix="/api/v1", tags=["immune"])


class ReplayRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dataset: str = "demo/normal"  # e.g. "demo/F2", "bench/S07"
    until: datetime | None = None  # replay only what had been ingested by then


def _fixture(name: str):
    from app.main import _fixture as fx  # mock mode for web development (WS5)

    return fx(name)


@router.post("/replay", response_model=schemas.Job)
def post_replay(req: ReplayRequest) -> schemas.Job:
    """Runs synchronously (a 30-day scenario takes seconds) and reports as a finished job."""
    try:
        result, dups, rejected = service.replay(req.dataset, req.until)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    job_id = "JOB-replay-" + hashlib.sha256(f"{req.dataset}|{req.until}".encode()).hexdigest()[:8]
    return schemas.Job(job_id=job_id, type="replay", state=schemas.JobState.done, progress_bp=10000, attempts=1,
                       worker="api", result_ref=f"{req.dataset}: {result.events_checked} events, {dups} duplicates dropped, "
                                                 f"{rejected} rejected, {len(result.alerts)} alerts, embedder {result.embedder}")


@router.get("/alerts", response_model=list[schemas.Alert])
def get_alerts(state: schemas.AlertState | None = None) -> list[schemas.Alert]:
    if settings.mock:
        return _fixture("alerts")
    r = service.current()
    alerts = r.alerts if r else []
    return [a for a in alerts if state is None or a.state == state]


@router.get("/complaint-clusters", response_model=list[schemas.ComplaintCluster])
def get_clusters() -> list[schemas.ComplaintCluster]:
    if settings.mock:
        return _fixture("complaint_clusters")
    r = service.current()
    return r.clusters if r else []


@router.get("/monitor/series", response_model=schemas.MetricSeries)
def get_series(metric: Literal["price", "usage", "payment", "band"] = "usage") -> schemas.MetricSeries:
    """Hourly mismatch rate of the served replay with the expected band (issue #25). 404 before any replay."""
    if settings.mock:
        return schemas.MetricSeries(dataset="mock", metric=metric, z_threshold=4.0, points=[])
    s = service.metric_series(metric)
    if s is None:
        raise HTTPException(404, "هنوز بازپخشی اجرا نشده است؛ اول یک سناریو را بازپخش کنید")
    return s
