"""Test generation for a rehearsal: positive, negative and boundary tests per approved rule.

A rule is matched to a TEMPLATE by the fields it references (no model involved):

| template | rule references                                  | `when.action` | inputs                                |
| price    | only item.* / band.*                              | price         | campaign catalog x channels           |
| tariff   | tariff.changed                                    | price         | pre-change items x channels           |
| sale     | charge.amount_irr (sale amount)                   | sale          | catalog x {early, on-time} renewal    |
| usage    | event.service_id / charge.rate / charge.charged_mb | usage         | domestic services x volumes           |
| payment  | charge.debits / charge.debit_total_irr            | payment       | catalog x {1, 2} callbacks            |

A rule no template fits is reported in `uncovered_rules` — never silently skipped.

Kinds
- positive: real input, `expect` = the rule's assert.
- boundary: for every threshold the assert compares an item field with (a literal or a band field),
  inputs at threshold - 1, threshold and threshold + 1; `expect` = the assert or its negation,
  whichever the ORACLE finds true for that input.
- negative: «یک صفر کم / یک صفر زیاد» mutations (price / 10, price x 10); `expect` as for boundary.

Volumes and the order of channels come from a seeded random.Random, so the same ruleset and seed
always give the same tests (the Hypothesis properties live in tests/test_rehearsal.py).
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from typing import Any

from sim import oracle

from app.rules import MissingData, approved, evaluate, field_refs
from app.rules.dsl import as_cond, is_ref, node
from app.schemas import CatalogItem, Cond, Rule, RuleSet, TariffBand, TestCase

from . import catalog as cat

PRICE_FIELDS = {"item.price_irr", "item.price_per_gb_irr"}


def template_of(rule: Rule) -> str | None:
    refs = field_refs(rule.assert_) | (field_refs(rule.when) if rule.when else set())
    if refs & {"charge.debits", "charge.debit_total_irr"}:
        return "payment"
    if refs & {"event.service_id", "charge.rate", "charge.charged_mb", "event.volume_mb"}:
        return "usage"
    if "tariff.changed" in refs:
        return "tariff"
    if "charge.amount_irr" in refs:
        return "sale"
    if refs and all(r.split(".", 1)[0] in ("item", "band") for r in refs):
        return "price"
    return None


def input_context(item: CatalogItem, band: TariffBand) -> dict[str, dict[str, Any]]:
    ctx = oracle.item_context(item, band)
    new = oracle.tariff_change(item, cat.LAUNCH_AT)
    ctx["tariff"] = {"price_irr": oracle.price(item, cat.LAUNCH_AT), "changed": new is not None}
    return ctx


def _truth(cond: Cond, ctx: dict) -> bool | None:
    try:
        return evaluate(cond, ctx)
    except MissingData:
        return None


def _applies(rule: Rule, ctx: dict) -> bool:
    return rule.when is None or _truth(rule.when, ctx) is True


def _thresholds(cond: Cond, band: TariffBand) -> list[tuple[str, int]]:
    """(item field, threshold) pairs the condition compares."""
    op, payload = node(as_cond(cond))
    if op in ("and", "or"):
        return [t for c in payload for t in _thresholds(c, band)]
    if op == "not":
        return _thresholds(payload, band)
    if op == "in":
        return []
    out = []
    a, b = payload
    for fld, other in ((a, b), (b, a)):
        if fld in PRICE_FIELDS:
            if isinstance(other, int) and not isinstance(other, bool):
                out.append((fld, other))
            elif is_ref(other) and other.startswith("band."):
                out.append((fld, getattr(band, other.split(".", 1)[1])))
    return out


def _price_for(item: CatalogItem, fld: str, target: int) -> int | None:
    """Price that puts `fld` of `item` at `target` (or the nearest value above it)."""
    if fld == "item.price_irr":
        return target
    if not item.data_mb or target < 0:
        return None
    return -(-target * item.data_mb // 1024)


class _Ids:
    def __init__(self, rule_id: str):
        self.rule_id, self.n = rule_id, 0

    def next(self, kind: str) -> str:
        self.n += 1
        return f"T-{self.rule_id}-{kind[0].upper()}-{self.n:04d}"


def _case(ids: _Ids, rule: Rule, kind: str, title: str, given: dict, when: dict, expect: Cond, scope: dict) -> TestCase:
    return TestCase(test_id=ids.next(kind), title=title, given=given, when=when, expect=expect, origin="rule",
                    origin_ref=rule.rule_id, scope=scope, kind=kind)


def _expect_for(rule: Rule, ctx: dict) -> tuple[Cond, bool] | None:
    t = _truth(rule.assert_, ctx)
    if t is None:
        return None
    return (rule.assert_ if t else Cond.model_validate({"not": rule.assert_.model_dump(by_alias=True, exclude_none=True)})), t


def _price_tests(rule: Rule, items: tuple[CatalogItem, ...], band: TariffBand, rng: random.Random, *,
                 mutate: bool) -> Iterator[TestCase]:
    ids = _Ids(rule.rule_id)
    at = cat.LAUNCH_AT.isoformat()
    bjson = band.model_dump(mode="json")
    thresholds = _thresholds(rule.assert_, band) if mutate else []
    for item in items:
        if not _applies(rule, input_context(item, band)):
            continue
        given = {"item": item.model_dump(mode="json"), "band": bjson}
        scope = {"product_family": "data", "sku": item.sku}
        for ch in cat.CHANNELS:
            yield _case(ids, rule, "positive", f"{item.sku} on {ch}", given, {"action": "price", "channel": ch, "at": at},
                        rule.assert_, scope)
        if not mutate:
            continue
        variants: list[tuple[str, str, int]] = []
        for fld, thr in thresholds:
            for d in (-1, 0, 1):
                p = _price_for(item, fld, thr + d)
                if p is not None and p > 0:
                    variants.append(("boundary", f"{fld} {'=' if d == 0 else '+1' if d > 0 else '-1'} {thr}", p))
        variants += [("negative", "missing zero (price / 10)", item.price_irr // 10), ("negative", "extra zero (price x 10)", item.price_irr * 10)]
        for kind, label, p in variants:
            mutated = item.model_copy(update={"price_irr": p})
            ctx = input_context(mutated, band)
            if not _applies(rule, ctx) or (ex := _expect_for(rule, ctx)) is None:
                continue
            expect, _ = ex
            ch = rng.choice(cat.CHANNELS)
            yield _case(ids, rule, kind, f"{item.sku} {label} -> price {p}", {"item": mutated.model_dump(mode="json"), "band": bjson},
                        {"action": "price", "channel": ch, "at": at}, expect, scope)


def _sale_tests(rule: Rule, rng: random.Random) -> Iterator[TestCase]:
    ids = _Ids(rule.rule_id)
    campaign = {"first_purchase_discount_bp": cat.FIRST_PURCHASE_DISCOUNT_BP}
    for item in cat.campaign_catalog():
        for early in (True, False):
            ctx = {"event": {"kind": "renewal", "early_renewal": early}}
            if not _applies(rule, ctx):
                continue
            yield _case(ids, rule, "positive", f"{'early ' if early else ''}renewal of {item.sku}",
                        {"item": item.model_dump(mode="json"), "campaign": campaign},
                        {"action": "sale", "kind": "renewal", "early": early, "first_purchase": False,
                         "channel": rng.choice(cat.CHANNELS), "at": cat.LAUNCH_AT.isoformat()},
                        rule.assert_, {"product_family": "data", "sku": item.sku})


def _usage_tests(rule: Rule, rng: random.Random, per_service: int = 24) -> Iterator[TestCase]:
    ids = _Ids(rule.rule_id)
    services = cat.services_payload()
    # `when` here can depend on what the system under test holds (registry.registered): the runner checks it on the
    # run's context and a case outside the rule's scope is not a failure of that rule
    applies = {"applies_if": rule.when.model_dump(by_alias=True, exclude_none=True)} if rule.when is not None else {}
    for svc in cat.DOMESTIC_SERVICES:
        volumes = [1, 2, 3] + sorted(rng.randint(4, 5000) for _ in range(per_service))
        for vol in volumes:
            kind = "boundary" if vol <= 3 else "positive"  # 1..3 MB sit on the ceil() rounding edges
            yield _case(ids, rule, kind, f"{vol} MB to {svc.service_id}", {"services": services},
                        {"action": "usage", "service_id": svc.service_id, "volume_mb": vol, "at": cat.LAUNCH_AT.isoformat(), **applies},
                        rule.assert_, {"product_family": "data", "service_id": svc.service_id})


def _payment_tests(rule: Rule, rng: random.Random) -> Iterator[TestCase]:
    ids = _Ids(rule.rule_id)
    for item in cat.campaign_catalog():
        for n in (1, 2):
            yield _case(ids, rule, "positive", f"{n} callback(s) for {item.sku}",
                        {"item": item.model_dump(mode="json")},
                        {"action": "payment", "callbacks": n, "channel": rng.choice(cat.CHANNELS), "at": cat.LAUNCH_AT.isoformat()},
                        rule.assert_, {"product_family": "data", "sku": item.sku})


def generate_tests(ruleset: RuleSet, seed: int = 42) -> tuple[list[TestCase], list[str]]:
    """(tests, uncovered approved rule ids)."""
    rng = random.Random(seed)
    items = cat.campaign_catalog()
    band = oracle.band([cat.INCIDENT_SKU])
    tests: list[TestCase] = []
    uncovered = []
    for rule in approved(ruleset):
        tpl = template_of(rule)
        if tpl == "price":
            new = list(_price_tests(rule, items, band, rng, mutate=True))
        elif tpl == "tariff":
            new = list(_price_tests(rule, cat.pre_change_items(), band, rng, mutate=False))
        elif tpl == "sale":
            new = list(_sale_tests(rule, rng))
        elif tpl == "usage":
            new = list(_usage_tests(rule, rng))
        elif tpl == "payment":
            new = list(_payment_tests(rule, rng))
        else:
            new = []
        if not new:
            uncovered.append(rule.rule_id)
        tests += new
    return tests, uncovered
