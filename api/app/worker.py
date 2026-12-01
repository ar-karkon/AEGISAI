"""Job queue in Postgres + worker process. Owner: WS3.

Producers (API routes):
    from app.worker import enqueue_job
    job_id = enqueue_job("rehearsal.run", {"ruleset_id": "RS-1", "sut_version": "buggy"})
    # respond with schemas.Job; the web app polls GET /api/v1/jobs/{job_id}

Handlers (each WS, in its own package) register with a decorator:
    from app.worker import JobContext, job_handler

    @job_handler("rehearsal.run")
    def run(payload: dict, ctx: JobContext) -> str | None:
        ctx.progress(5000)                  # basis points, also a heartbeat
        return "RH-0007"                    # result_ref shown in the Job

A handler module is imported by the worker if it is listed in HANDLER_MODULES (missing ones are skipped).
A raised exception retries with backoff until max_attempts, then the job is `failed` with the error text.
Claiming uses SELECT … FOR UPDATE SKIP LOCKED, so any number of workers can run. A running job whose
heartbeat is older than STALE_AFTER (worker died) is claimed again.

Run:  python -m app.worker            (the `worker` service in compose.yaml)
      python -m app.worker --once     (process what is queued, then exit; for tests and scripts)
"""

from __future__ import annotations

import argparse
import importlib
import logging
import os
import signal
import socket
import time
import traceback
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from . import audit, schemas
from .db import get_session
from .models import JobRow

log = logging.getLogger("aegis.worker")

Handler = Callable[[dict[str, Any], "JobContext"], str | None]
HANDLERS: dict[str, Handler] = {}

# modules that register handlers; owners add theirs here (a missing module is skipped with a warning)
HANDLER_MODULES = [
    "app.rehearsal.jobs",  # WS1: rehearsal.run
    "app.rules.jobs",  # WS2: document.extract
    "app.agent.jobs",  # WS2: alert.investigate
    "app.memory.jobs",  # WS2: incident.propose_test
    "app.immune.jobs",  # WS4: replay
]

STALE_AFTER = timedelta(minutes=5)
POLL_S = 1.0
BACKOFF_S = (5, 30, 120)


class JobFailed(Exception):
    """Raise from a handler to fail the job at once, without retries."""


def job_handler(job_type: str) -> Callable[[Handler], Handler]:
    def deco(fn: Handler) -> Handler:
        if job_type in HANDLERS and HANDLERS[job_type] is not fn:
            raise ValueError(f"job type {job_type!r} already has a handler")
        HANDLERS[job_type] = fn
        return fn

    return deco


@job_handler("system.echo")
def _echo(payload: dict[str, Any], ctx: JobContext) -> str | None:
    """Smoke test for the queue (and for `make demo` checks)."""
    if payload.get("fail"):
        raise RuntimeError(str(payload["fail"]))
    return str(payload.get("result_ref", "ok"))


def load_handlers() -> None:
    for name in HANDLER_MODULES:
        try:
            importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name != name:
                raise
            log.info("handler module %s not built yet; skipped", name)


# ---------------------------------------------------------------- producer side

def enqueue_job(type: str, payload: dict[str, Any] | None = None, *, max_attempts: int = 3,
                session: Session | None = None) -> str:
    """Queue a job and return its id. With `session=` the job is queued only if your transaction commits."""
    job = JobRow(job_id=f"job_{uuid.uuid4().hex[:12]}", type=type, payload=payload or {},
                 state=schemas.JobState.queued.value, max_attempts=max_attempts)
    if session is not None:
        session.add(job)
        session.flush()
    else:
        with get_session() as s:
            s.add(job)
    return job.job_id


def get_job(job_id: str) -> schemas.Job | None:
    with get_session() as s:
        row = s.get(JobRow, job_id)
        return row.to_schema() if row else None


def list_jobs(limit: int = 50, type: str | None = None) -> list[schemas.Job]:
    q = select(JobRow).order_by(JobRow.created_at.desc()).limit(min(max(limit, 1), 500))
    if type:
        q = q.where(JobRow.type == type)
    with get_session() as s:
        return [r.to_schema() for r in s.scalars(q)]


# ---------------------------------------------------------------- worker side

class JobContext:
    def __init__(self, job_id: str, attempt: int, worker: str):
        self.job_id, self.attempt, self.worker = job_id, attempt, worker

    def progress(self, bp: int) -> None:
        bp = max(0, min(10000, int(bp)))
        with get_session() as s:
            row = s.get(JobRow, self.job_id, with_for_update=True)
            if _owns(row, self.attempt, self.worker):
                row.progress_bp, row.heartbeat_at = bp, datetime.now(UTC)


def _owns(row: JobRow | None, attempt: int, worker: str) -> bool:
    """True only for the claim this worker holds now: a stale attempt (reclaimed after its heartbeat died) loses it."""
    return row is not None and row.state == schemas.JobState.running.value and row.attempts == attempt and row.worker == worker


def claim(worker: str) -> tuple[str, str, dict[str, Any], int] | None:
    """Take the oldest runnable job (queued and due, or running with a dead heartbeat)."""
    now = datetime.now(UTC)
    with get_session() as s:
        row = s.scalars(
            select(JobRow)
            .where(or_(
                (JobRow.state == schemas.JobState.queued.value) & (JobRow.run_after <= now),
                (JobRow.state == schemas.JobState.running.value) & (JobRow.heartbeat_at < now - STALE_AFTER),
            ))
            .order_by(JobRow.run_after, JobRow.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if row is None:
            return None
        row.state, row.worker = schemas.JobState.running.value, worker
        row.attempts += 1
        row.started_at = row.heartbeat_at = now
        row.error = None
        return row.job_id, row.type, dict(row.payload), row.attempts


def _finish(job_id: str, attempt: int, worker: str, *, result_ref: str | None = None, error: str | None = None,
            retry: bool = False) -> bool:
    """Record the outcome of one attempt. Returns False (and changes nothing) if the claim was lost meanwhile."""
    now = datetime.now(UTC)
    with get_session() as s:
        row = s.get(JobRow, job_id, with_for_update=True)
        if not _owns(row, attempt, worker):
            log.warning("job %s attempt %d by %s finished after losing its claim; outcome dropped", job_id, attempt, worker)
            return False
        if error is None:
            row.state, row.progress_bp, row.result_ref, row.finished_at = schemas.JobState.done.value, 10000, result_ref, now
        elif retry and row.attempts < row.max_attempts:
            row.state, row.error = schemas.JobState.queued.value, error
            row.run_after = now + timedelta(seconds=BACKOFF_S[min(row.attempts, len(BACKOFF_S)) - 1])
        else:
            row.state, row.error, row.finished_at = schemas.JobState.failed.value, error, now
        audit.write("system:worker", f"job.{row.state}", job_id,
                    {"type": row.type, "attempt": row.attempts, "worker": row.worker, "result_ref": result_ref,
                     "error": error and error[:500]}, session=s)
    return True


def run_one(worker: str) -> bool:
    """Claim and run one job. Returns False when nothing was runnable."""
    claimed = claim(worker)
    if claimed is None:
        return False
    job_id, job_type, payload, attempt = claimed
    handler = HANDLERS.get(job_type)
    if handler is None:
        _finish(job_id, attempt, worker, error=f"no handler for job type {job_type!r}")
        return True
    log.info("job %s (%s) attempt %d", job_id, job_type, attempt)
    try:
        ref = handler(payload, JobContext(job_id, attempt, worker))
    except JobFailed as e:
        _finish(job_id, attempt, worker, error=str(e) or "failed")
    except Exception as e:  # noqa: BLE001 - any handler error is recorded on the job, never crashes the worker
        log.warning("job %s failed: %s", job_id, e)
        _finish(job_id, attempt, worker, error=f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=5)}", retry=True)
    else:
        _finish(job_id, attempt, worker, result_ref=ref)
    return True


def run_until_empty(worker: str = "test") -> int:
    n = 0
    while run_one(worker):
        n += 1
    return n


def main() -> None:
    parser = argparse.ArgumentParser(description="AEGIS job worker")
    parser.add_argument("--once", action="store_true", help="process queued jobs, then exit")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    load_handlers()
    name = f"{socket.gethostname()}-{os.getpid()}"
    log.info("worker %s up; handlers: %s", name, ", ".join(sorted(HANDLERS)))
    if args.once:
        log.info("processed %d jobs", run_until_empty(name))
        return

    stop = False

    def _stop(*_: object) -> None:
        nonlocal stop
        stop = True

    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    while not stop:
        try:
            if not run_one(name):
                time.sleep(POLL_S)
        except Exception:  # DB not ready / connection lost: wait and retry
            log.exception("worker loop error; retrying in 5s")
            time.sleep(5)


if __name__ == "__main__":
    # `python -m app.worker` runs this file as __main__, but handlers register on the module `app.worker`
    # (they import it by name). Run main() from that module so the worker sees their HANDLERS table.
    import app.worker  # noqa: PLW0406 - deliberate: the module, not __main__

    app.worker.main()
