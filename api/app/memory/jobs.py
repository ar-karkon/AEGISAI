"""Worker handler (WS2): `incident.propose_test`. Imported by app.worker (HANDLER_MODULES)."""

from __future__ import annotations

from typing import Any

from ..worker import JobContext, JobFailed, job_handler
from .incident_to_test import NotConfirmed
from .store import NotFound


@job_handler("incident.propose_test")
def propose(payload: dict[str, Any], ctx: JobContext) -> str:
    from ..agent import service

    try:
        done = service.run_proposal(payload["incident_id"])
    except (NotFound, NotConfirmed) as e:
        raise JobFailed(f"{type(e).__name__}: {e}") from e
    if done.test_id is None:
        if done.model_error:
            raise RuntimeError(done.error)  # gateway problem: the worker retries with backoff
        raise JobFailed(done.error or "rejected")  # the model's tests failed validation: a retry would not help
    return done.test_id
