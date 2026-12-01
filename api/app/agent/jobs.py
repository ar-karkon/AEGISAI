"""Worker handlers (WS2): `alert.investigate`, `document.extract`. Imported by app.worker (HANDLER_MODULES).

The worker is a separate process: it has no API memory, so `alert.investigate` rebuilds the monitor's
replay from (dataset, until) and checks the alert's fingerprint before investigating.
Outcomes that a retry cannot change (not found, wrong state, replay mismatch) fail at once (JobFailed);
anything else raises and is retried by the worker with backoff.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ..memory import NotFound, StateError
from ..worker import JobContext, JobFailed, job_handler
from . import service


@job_handler("alert.investigate")
def investigate(payload: dict[str, Any], ctx: JobContext) -> str:
    until = datetime.fromisoformat(payload["until"]) if payload.get("until") else None
    try:
        src = service.worker_source(payload["dataset"], until, payload["fingerprint"])
        ctx.progress(500)
        return service.run_investigation(src, payload["alert_id"],
                                         on_progress=lambda used, budget: ctx.progress(500 + 9000 * min(used, budget) // budget))
    except (NotFound, StateError, service.ReplayMismatch, ValueError, FileNotFoundError) as e:
        raise JobFailed(f"{type(e).__name__}: {e}") from e


@job_handler("document.extract")
def extract(payload: dict[str, Any], ctx: JobContext) -> str:
    try:
        done = service.run_extraction(payload["document_id"])
    except (NotFound, StateError) as e:
        raise JobFailed(f"{type(e).__name__}: {e}") from e
    if done.failed_all or done.ruleset_id is None:
        raise RuntimeError("model unavailable for every clause; nothing saved")  # retried with backoff
    return done.ruleset_id
