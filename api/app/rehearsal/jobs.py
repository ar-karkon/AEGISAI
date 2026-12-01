"""Worker handler (WS1): `rehearsal.run`. Imported by app.worker (HANDLER_MODULES).

Payload: {"rehearsal_id", "ruleset_id", "sut_version", "faults": [...] | null}. The API stores the
rehearsal row (and the ruleset) before queueing, so the handler only needs ids.
"""

from __future__ import annotations

from typing import Any

from app.worker import JobContext, JobFailed, job_handler

from . import service


@job_handler("rehearsal.run")
def run(payload: dict[str, Any], ctx: JobContext) -> str:
    try:
        rs = service.resolve_ruleset(payload.get("ruleset_id"))
        service.check_faults(payload["sut_version"], payload.get("faults"))
    except (service.RulesetNotFound, service.NothingApproved, ValueError) as e:
        raise JobFailed(f"{type(e).__name__}: {e}") from e  # a retry would not help
    ctx.progress(1000)
    service.execute(payload["rehearsal_id"], rs, payload["sut_version"], payload.get("faults"), started=True)
    return payload["rehearsal_id"]
