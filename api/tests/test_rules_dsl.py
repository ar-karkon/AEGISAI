"""Rule DSL (WS1): operators, whitelist, missing data, three-valued and/or, boundaries (Hypothesis)."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.rules import (
    DSLError,
    DSLTypeError,
    MissingData,
    UnknownFieldError,
    check_ruleset,
    evaluate,
    field_refs,
    load_ruleset,
    validate,
)
from app.rules.fields import FIELDS

ROOT_FIXTURE = __import__("pathlib").Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "ruleset.json"

CTX = {"item": {"sku": "DATA-48G-180D", "kind": "standard", "price_irr": 1150000, "price_per_gb_irr": 23958, "data_mb": 49152},
       "band": {"floor_per_gb_irr": 11979, "ceiling_per_gb_irr": 559104},
       "event": {"service_id": "DS-MSG-A", "first_purchase": True},
       "registry": {"domestic": ["DS-MSG-A", "DS-WEB-A"]}}


@pytest.mark.parametrize("cond,want", [
    ({"eq": ["item.price_irr", 1150000]}, True),
    ({"neq": ["item.price_irr", 1150000]}, False),
    ({"lt": ["item.price_irr", 1150001]}, True),
    ({"lte": ["item.price_irr", 1150000]}, True),
    ({"gt": ["item.price_irr", 1150000]}, False),
    ({"gte": ["item.price_irr", 1150000]}, True),
    ({"eq": ["item.kind", "standard"]}, True),
    ({"in": ["event.service_id", "registry.domestic"]}, True),
    ({"in": ["item.sku", ["A", "B"]]}, False),
    ({"and": [{"eq": ["item.kind", "standard"]}, {"gte": ["item.price_per_gb_irr", "band.floor_per_gb_irr"]}]}, True),
    ({"or": [{"eq": ["item.kind", "special"]}, {"eq": ["item.sku", "DATA-48G-180D"]}]}, True),
    ({"not": {"eq": ["item.kind", "standard"]}}, False),
    ({"eq": ["event.first_purchase", True]}, True),
])
def test_operators(cond, want):
    validate(cond)
    assert evaluate(cond, CTX) is want


def test_unknown_field_is_an_error_not_false():
    with pytest.raises(UnknownFieldError):
        evaluate({"eq": ["item.prise_irr", 1]}, CTX)
    with pytest.raises(UnknownFieldError):
        validate({"and": [{"eq": ["item.kind", "standard"]}, {"gt": ["band.flor", 1]}]})


def test_plain_strings_are_literals():
    assert evaluate({"eq": ["item.sku", "DATA-48G-180D"]}, CTX)
    assert field_refs({"eq": ["item.sku", "DATA-48G-180D"]}) == {"item.sku"}


def test_missing_value_raises_missing_data():
    with pytest.raises(MissingData) as e:
        evaluate({"eq": ["item.days", 180]}, CTX)
    assert e.value.field == "item.days"


def test_kleene_and_or():
    missing = {"eq": ["item.days", 180]}
    false = {"eq": ["item.kind", "special"]}
    true = {"eq": ["item.kind", "standard"]}
    assert evaluate({"and": [missing, false]}, CTX) is False
    assert evaluate({"or": [missing, true]}, CTX) is True
    with pytest.raises(MissingData):
        evaluate({"and": [missing, true]}, CTX)
    with pytest.raises(MissingData):
        evaluate({"or": [missing, false]}, CTX)


@pytest.mark.parametrize("cond", [
    {"eq": ["item.price_irr"]},
    {"eq": ["item.price_irr", 1, 2]},
    {"and": []},
    {"eq": ["item.price_irr", 1], "neq": ["item.price_irr", 2]},
    {},
])
def test_malformed(cond):
    with pytest.raises(DSLError):
        validate(cond)


@pytest.mark.parametrize("cond", [
    {"lt": ["item.kind", "z"]},  # ordering on strings
    {"eq": ["item.price_irr", "1150000"]},  # number vs string
    {"eq": ["event.first_purchase", 1]},  # bool is not a number
    {"in": ["item.sku", "item.kind"]},  # haystack must be a list
])
def test_type_errors(cond):
    with pytest.raises(DSLTypeError):
        evaluate(cond, CTX)


def test_context_type_is_checked():
    with pytest.raises(DSLTypeError):
        evaluate({"eq": ["item.price_irr", 1]}, {"item": {"price_irr": True}})


def test_fixture_ruleset_loads_and_is_on_the_whitelist():
    rs = load_ruleset(ROOT_FIXTURE)
    assert check_ruleset(rs) == {}
    for rule in rs.rules:
        assert field_refs(rule.assert_) <= set(FIELDS)


def test_load_rejects_unknown_field():
    rs = {"id": "RS", "document_id": "D", "version": 1, "rules": [{
        "rule_id": "R-X", "description": "x", "assert": {"eq": ["item.colour", "red"]}, "severity": "block",
        "source": {"document_id": "D", "clause_no": "1"}}]}
    with pytest.raises(DSLError):
        load_ruleset(rs)
    assert "R-X" in check_ruleset(load_ruleset(rs, strict=False))


# ---------------------------------------------------------------- boundaries (Hypothesis)

ints = st.integers(min_value=-(10**12), max_value=10**12)


@given(ints, ints)
def test_comparisons_match_python_on_the_boundary(x, t):
    ctx = {"item": {"price_irr": x}}
    for d in (-1, 0, 1):
        thr = t if d else x  # also hit x == threshold exactly
        assert evaluate({"lt": ["item.price_irr", thr]}, ctx) is (x < thr)
        assert evaluate({"lte": ["item.price_irr", thr]}, ctx) is (x <= thr)
        assert evaluate({"gt": ["item.price_irr", thr]}, ctx) is (x > thr)
        assert evaluate({"gte": ["item.price_irr", thr]}, ctx) is (x >= thr)
        assert evaluate({"eq": ["item.price_irr", thr]}, ctx) is (x == thr)


@given(ints, ints, ints)
def test_band_rule_is_inclusive(price, lo, width):
    hi = lo + abs(width)
    ctx = {"item": {"price_per_gb_irr": price}, "band": {"floor_per_gb_irr": lo, "ceiling_per_gb_irr": hi}}
    cond = {"and": [{"gte": ["item.price_per_gb_irr", "band.floor_per_gb_irr"]},
                    {"lte": ["item.price_per_gb_irr", "band.ceiling_per_gb_irr"]}]}
    assert evaluate(cond, ctx) is (lo <= price <= hi)
    assert evaluate({"not": cond}, ctx) is not (lo <= price <= hi)


@given(st.lists(st.booleans(), min_size=1, max_size=6))
def test_and_or_agree_with_all_any(bits):
    conds = [{"eq": ["item.kind", "standard" if b else "special"]} for b in bits]
    ctx = {"item": {"kind": "standard"}}
    assert evaluate({"and": conds}, ctx) is all(bits)
    assert evaluate({"or": conds}, ctx) is any(bits)
