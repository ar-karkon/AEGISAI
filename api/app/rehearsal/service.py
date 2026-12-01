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

from app.rules import DSLError, approved, load_ruleset
from app.rules.loader import rule_problems
from app.schemas import FaultFamily, Job, RehearsalReport, RuleSet, SutVersion, TestCase

from .ruleset_demo import DEMO_RULESET_ID, demo_ruleset
from .runner import rehearse
from .store import get_backend


class RulesetNotFound(LookupError):
    pass


class NothingApproved(Exception):
    """No approved rule: a rehearsal would run zero tests and could only claim a false «ready»."""


def new_id() -> str:
    return f"RH-{uuid.uuid4().hex[:8]}"


def resolve_ruleset(ruleset_id: str | None, inline: RuleSet | dict | None = None) -> RuleSet:
    """Inline ruleset > WS2's store (extracted, reviewed rulesets) > rehearsal store > demo ruleset from code.

    Only APPROVED rules run, so only they must pass the whitelist; drafts may still be under review.
    """
    if inline is not None:
        return _checked(load_ruleset(inline, strict=False))
    if ruleset_id:
        from app.memory.store import get_store  # WS2

        stored = get_store().get_ruleset(ruleset_id) or get_backend().get_ruleset(ruleset_id)
        if stored is not None:
            return _checked(load_ruleset(stored, strict=False))
        if ruleset_id == DEMO_RULESET_ID:
            return demo_ruleset()
    raise RulesetNotFound(ruleset_id or "")


def _checked(rs: RuleSet) -> RuleSet:
    if not approved(rs):
        raise NothingApproved(f"{rs.id} has no approved rule; approve the rules first (POST /rulesets/{rs.id}/approve)")
    for rule in approved(rs):
        if problems := rule_problems(rule):
            raise DSLError(f"rule {rule.rule_id}: {problems[0]}")
    return rs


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
