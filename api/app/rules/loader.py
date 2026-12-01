"""Load a RuleSet and check every rule against the whitelist before it can be used.

`load_ruleset` accepts a RuleSet, a dict or a JSON path. A rule with an unknown field or a
malformed condition is not dropped silently: `check_ruleset` returns the problems per rule and
`load_ruleset(strict=True)` raises on the first one.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.schemas import Rule, RuleSet, RuleStatus

from .dsl import DSLError, validate


def rule_problems(rule: Rule) -> list[str]:
    problems = []
    for part, cond in (("when", rule.when), ("assert", rule.assert_)):
        if cond is None:
            continue
        try:
            validate(cond)
        except DSLError as e:
            problems.append(f"{part}: {e}")
    return problems


def check_ruleset(rs: RuleSet) -> dict[str, list[str]]:
    """rule_id -> problems (only rules that have any)."""
    return {r.rule_id: p for r in rs.rules if (p := rule_problems(r))}


def load_ruleset(src: RuleSet | dict[str, Any] | str | Path, *, strict: bool = True) -> RuleSet:
    if isinstance(src, RuleSet):
        rs = src
    elif isinstance(src, dict):
        rs = RuleSet.model_validate(src)
    else:
        rs = RuleSet.model_validate(json.loads(Path(src).read_text(encoding="utf-8")))
    if strict and (bad := check_ruleset(rs)):
        rid, problems = next(iter(bad.items()))
        raise DSLError(f"rule {rid}: {problems[0]}")
    return rs


def approved(rs: RuleSet) -> list[Rule]:
    return [r for r in rs.rules if r.status == RuleStatus.approved]
