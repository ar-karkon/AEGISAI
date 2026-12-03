"""Rule review routes (WS1): an expert reads, edits and approves rules; approval locks the version.

GET   /api/v1/rulesets/{ruleset_id}/rules/{rule_id}     one rule
PATCH /api/v1/rulesets/{ruleset_id}/rules/{rule_id}     a HUMAN edits it (description, when, assert, severity, status)
POST  /api/v1/rulesets/{ruleset_id}/approve             a HUMAN approves and locks the version

PLAN names the rule route /rules/{id}; a rule id (R-PRICE-BAND) repeats in every version of a ruleset,
so the route names the ruleset too.

Rules (enforced here, for every caller):
- only an actor "human:<role>" may edit or approve — the model proposes, a person decides;
- every edited or approved condition passes the field whitelist (app/rules/fields.py), else 422;
- a rule cannot be approved without a source clause (document id and clause number);
- approval: the listed rules (default: every `draft` rule) become `approved`, then the ruleset is locked
  with who and when. `unresolved` rules stay unresolved — an ambiguous clause needs an answer first
  (PATCH status after the expert resolves it) — and `rejected` rules stay out;
- a locked ruleset is never changed (409); a new extraction makes a new version.
Each edit and each approval writes an audit entry (`rule.edit`, `ruleset.lock`).

Storage is WS2's store (app/memory/store.py): the database when it answers, process memory otherwise.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.schemas import Cond, Rule, RuleSet, RuleStatus, Severity

from .loader import rule_problems

router = APIRouter(prefix="/api/v1/rulesets", tags=["rules"])
_HUMAN = re.compile(r"^human:[\w.\-/]+$")


class RulePatch(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)
    actor: str
    description: str | None = None
    when: Cond | None = None
    clear_when: bool = False  # set `when` to None (always applies)
    assert_: Cond | None = Field(default=None, alias="assert")
    severity: Severity | None = None
    status: RuleStatus | None = None


class ApproveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    actor: str
    rule_ids: list[str] | None = None  # default: every draft rule


def _store():
    from app.memory.store import get_store  # WS2

    return get_store()


def _audit(actor: str, action: str, ref: str, detail: dict[str, Any]) -> None:
    from app import llm  # same sink as WS2: the audit table with a database, the log without

    llm.write_audit(actor=actor, action=action, object_ref=ref, detail=detail)


def _human(actor: str) -> None:
    if not _HUMAN.match(actor):
        raise HTTPException(403, f"این کار فقط با تأیید انسان انجام می‌شود (actor باید human:<نقش> باشد، نه {actor!r})")


def _ruleset(ruleset_id: str) -> RuleSet:
    rs = _store().get_ruleset(ruleset_id)
    if rs is None:
        from app.rehearsal.ruleset_demo import DEMO_RULESET_ID, demo_ruleset

        if ruleset_id == DEMO_RULESET_ID:
            return demo_ruleset()
        raise HTTPException(404, f"قاعده‌نامه {ruleset_id} پیدا نشد")
    return rs


def _rule(rs: RuleSet, rule_id: str) -> tuple[int, Rule]:
    for i, r in enumerate(rs.rules):
        if r.rule_id == rule_id:
            return i, r
    raise HTTPException(404, f"قاعده {rule_id} در {rs.id} نیست")


def _approvable(rule: Rule) -> None:
    if problems := rule_problems(rule):
        raise HTTPException(422, f"{rule.rule_id}: شرط قاعده نامعتبر است ({problems[0]})")
    if not rule.source.document_id.strip() or not rule.source.clause_no.strip():
        raise HTTPException(422, f"{rule.rule_id}: قاعده بدون بند مرجع تأیید نمی‌شود")


def _save(rs: RuleSet) -> None:
    from app.memory.store import StateError

    try:
        _store().save_ruleset(rs)
    except StateError as e:
        raise HTTPException(409, str(e)) from e


@router.get("/{ruleset_id}/rules/{rule_id}", response_model=Rule)
def get_rule(ruleset_id: str, rule_id: str) -> Rule:
    return _rule(_ruleset(ruleset_id), rule_id)[1]


@router.patch("/{ruleset_id}/rules/{rule_id}", response_model=Rule)
def patch_rule(ruleset_id: str, rule_id: str, body: RulePatch) -> Rule:
    _human(body.actor)
    rs = _ruleset(ruleset_id)
    if rs.locked:
        raise HTTPException(409, f"{ruleset_id} قفل است؛ نسخه تازه بسازید و آن را ویرایش کنید")
    i, rule = _rule(rs, rule_id)
    update: dict[str, Any] = {}
    if body.description is not None:
        update["description"] = body.description
    if body.clear_when:
        update["when"] = None
    elif body.when is not None:
        update["when"] = body.when
    if body.assert_ is not None:
        update["assert_"] = body.assert_
    if body.severity is not None:
        update["severity"] = body.severity
    if body.status is not None:
        update["status"] = body.status
    if not update:
        raise HTTPException(422, "تغییری فرستاده نشد")
    edited = rule.model_copy(update=update)
    if problems := rule_problems(edited):
        raise HTTPException(422, f"{rule_id}: شرط قاعده نامعتبر است ({problems[0]})")
    if edited.status == RuleStatus.approved:
        _approvable(edited)
    if edited.when != rule.when or edited.assert_ != rule.assert_:
        edited = edited.model_copy(update={"proposed_by": "human"})  # the expert rewrote the condition
    rules = list(rs.rules)
    rules[i] = edited
    _save(rs.model_copy(update={"rules": rules}))
    _audit(body.actor, "rule.edit", f"{ruleset_id}/{rule_id}",
           {"changed": sorted(k.rstrip("_") for k in update), "status": edited.status.value})
    return edited


@router.post("/{ruleset_id}/approve", response_model=RuleSet)
def approve_ruleset(ruleset_id: str, body: ApproveIn) -> RuleSet:
    _human(body.actor)
    rs = _ruleset(ruleset_id)
    if rs.locked:
        raise HTTPException(409, f"{ruleset_id} پیش‌تر به دست {rs.locked_by} قفل شده است")
    ids = set(body.rule_ids) if body.rule_ids is not None else {r.rule_id for r in rs.rules if r.status == RuleStatus.draft}
    unknown = ids - {r.rule_id for r in rs.rules}
    if unknown:
        raise HTTPException(404, f"این قاعده‌ها در {ruleset_id} نیستند: {sorted(unknown)}")
    rules = []
    for r in rs.rules:
        if r.rule_id in ids:
            if r.status == RuleStatus.unresolved:
                raise HTTPException(409, f"{r.rule_id} به بندی مبهم ارجاع می‌دهد؛ اول ابهام را رفع کنید")
            if r.status == RuleStatus.rejected:
                raise HTTPException(409, f"{r.rule_id} رد شده است؛ برای تأیید، اول آن را به پیش‌نویس برگردانید")
            r = r.model_copy(update={"status": RuleStatus.approved})
            _approvable(r)
        rules.append(r)
    if not any(r.status == RuleStatus.approved for r in rules):
        raise HTTPException(422, "قاعده‌نامه قفل‌شده دست‌کم یک قاعده تأییدشده لازم دارد")
    locked = rs.model_copy(update={"rules": rules, "locked": True, "locked_by": body.actor, "locked_at": datetime.now(UTC)})
    _save(locked)
    _audit(body.actor, "ruleset.lock", ruleset_id,
           {"approved": sorted(r.rule_id for r in rules if r.status == RuleStatus.approved),
            "unresolved": sorted(r.rule_id for r in rules if r.status == RuleStatus.unresolved),
            "rejected": sorted(r.rule_id for r in rules if r.status == RuleStatus.rejected), "version": rs.version})
    return locked
