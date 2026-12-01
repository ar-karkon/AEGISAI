"""Rehearsal service: resolve the ruleset, run with the memory's regression tests, store the result.

Used by the API route (inline run) and by the `rehearsal.run` worker handler (queued run).

Memory (docs/PLAN.md module 5): every active, human-approved incident test from WS2's store runs in
every rehearsal and blocks the launch when it fails. Tests marked `needs_review` are not active and
do not run.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sim.faults import for_version

from app.rules import load_ruleset
from app.schemas import FaultFamily, Job, RehearsalReport, RuleSet, SutVersion, TestCase

from .ruleset_demo import DEMO_RULESET_ID, demo_ruleset
from .runner import rehearse
from .store import get_backend


class RulesetNotFound(LookupError):
    pass


def new_id() -> str:
    return f"RH-{uuid.uuid4().hex[:8]}"


def resolve_ruleset(ruleset_id: str | None, inline: RuleSet | dict | None = None) -> RuleSet:
    """Inline ruleset (validated against the field whitelist) > stored ruleset > demo ruleset from code."""
    if inline is not None:
        return load_ruleset(inline)
    if ruleset_id:
        stored = get_backend().get_ruleset(ruleset_id)
        if stored is not None:
            return load_ruleset(stored)
        if ruleset_id == DEMO_RULESET_ID:
            return demo_ruleset()
    raise RulesetNotFound(ruleset_id or "")


def check_faults(sut_version: SutVersion | str, faults: Iterable[FaultFamily | str] | None) -> None:
    """ValueError if switches are asked for a version that has none (fixed/normal)."""
    for_version(sut_version, faults)


def memory_tests() -> list[TestCase]:
    from app.memory.store import get_store  # WS2

    return [t for t in get_store().active_tests() if t.origin == "incident"]


def execute(rehearsal_id: str, rs: RuleSet, sut_version: SutVersion | str, faults: Iterable[FaultFamily | str] | None = None,
            *, job: Job | None = None, started: bool = False) -> RehearsalReport:
    backend = get_backend()
    if not started:
        backend.start(rehearsal_id, rs, SutVersion(sut_version).value)
    report, results = rehearse(rs, sut_version, faults=faults, memory_tests=memory_tests(), rehearsal_id=rehearsal_id)
    backend.finish(report, results, job=job)
    return report
