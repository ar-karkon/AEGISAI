"""Evaluator for the rule DSL (`schemas.Cond`): eq neq lt lte gt gte in and or not.

No code execution, no arithmetic, no free text: a condition is a tree of the ten operators over
whitelisted fields (fields.py) and literals.

Semantics
- Comparisons take exactly two operands. Numbers compare with numbers (bool is NOT a number),
  strings with strings (ordering on strings is a type error), `eq`/`neq` also accept bools/lists.
- `in`: [needle, haystack]; haystack is a list literal or a field holding a list.
- Missing data (field allowed but absent/None in the context) raises MissingData. The runner
  turns that into outcome `unknown`, never into pass or fail.
- `and`/`or` follow three-valued (Kleene) logic: `and` is False if any operand is False even when
  another is missing; True only if all are True; otherwise MissingData. `or` is the dual.
- Unknown field, wrong arity, more than one key in a node, or type mismatch raise DSLError
  subclasses: an extracted rule that is malformed must stop, not quietly evaluate to False.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from app.schemas import Cond

from .fields import FIELDS, NAMESPACES

COMPARISONS = ("eq", "neq", "lt", "lte", "gt", "gte")
_KEYS = {"eq": "eq", "neq": "neq", "lt": "lt", "lte": "lte", "gt": "gt", "gte": "gte",
         "in_": "in", "and_": "and", "or_": "or", "not_": "not"}

Context = Mapping[str, Mapping[str, Any]]


class DSLError(Exception):
    """Malformed rule or context."""


class UnknownFieldError(DSLError):
    pass


class DSLTypeError(DSLError):
    pass


class MissingData(Exception):
    """A referenced field has no value in this context (outcome `unknown`)."""

    def __init__(self, field: str):
        super().__init__(field)
        self.field = field


# ------------------------------------------------------------------ structure

def as_cond(cond: Cond | Mapping[str, Any]) -> Cond:
    return cond if isinstance(cond, Cond) else Cond.model_validate(cond)


def node(cond: Cond) -> tuple[str, Any]:
    """The single (operator, payload) of a node; DSLError if zero or several keys are set."""
    set_keys = [(op, getattr(cond, attr)) for attr, op in _KEYS.items() if getattr(cond, attr) is not None]
    if len(set_keys) != 1:
        raise DSLError(f"condition node must have exactly one operator, got {[k for k, _ in set_keys] or 'none'}")
    return set_keys[0]


def is_ref(operand: Any) -> bool:
    return isinstance(operand, str) and "." in operand and operand.split(".", 1)[0] in NAMESPACES


def check_ref(path: str) -> None:
    if path not in FIELDS:
        raise UnknownFieldError(f"field not allowed: {path!r}")


def field_refs(cond: Cond | Mapping[str, Any]) -> set[str]:
    """Every field reference in the tree (validates the shape on the way)."""
    cond = as_cond(cond)
    op, payload = node(cond)
    if op in ("and", "or"):
        return set().union(*(field_refs(c) for c in payload)) if payload else set()
    if op == "not":
        return field_refs(payload)
    refs: set[str] = set()
    for operand in payload:
        items = operand if isinstance(operand, list) else [operand]
        refs |= {o for o in items if is_ref(o)}
    return refs


def validate(cond: Cond | Mapping[str, Any]) -> None:
    """Static check: shape, arity and whitelist. Raises DSLError."""
    cond = as_cond(cond)
    op, payload = node(cond)
    if op in ("and", "or"):
        if not payload:
            raise DSLError(f"`{op}` needs at least one operand")
        for c in payload:
            validate(c)
        return
    if op == "not":
        validate(payload)
        return
    if len(payload) != 2:
        raise DSLError(f"`{op}` takes exactly two operands, got {len(payload)}")
    for ref in field_refs(cond):
        check_ref(ref)


# ------------------------------------------------------------------ evaluation

def resolve(operand: Any, ctx: Context) -> Any:
    if isinstance(operand, list):
        return [resolve(o, ctx) for o in operand]
    if not is_ref(operand):
        return operand
    check_ref(operand)
    ns, key = operand.split(".", 1)
    value = (ctx.get(ns) or {}).get(key)
    if value is None:
        raise MissingData(operand)
    want = FIELDS[operand]
    if want is int and (isinstance(value, bool) or not isinstance(value, int)):
        raise DSLTypeError(f"{operand} must be int, got {type(value).__name__}")
    if want is not int and not isinstance(value, want):
        raise DSLTypeError(f"{operand} must be {want}, got {type(value).__name__}")
    return value


def _number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool)


def _compare(op: str, a: Any, b: Any) -> bool:
    if op in ("eq", "neq"):
        if _number(a) != _number(b) or (not _number(a) and type(a) is not type(b)):
            raise DSLTypeError(f"`{op}` between {type(a).__name__} and {type(b).__name__}")
        return (a == b) if op == "eq" else (a != b)
    if not (_number(a) and _number(b)):
        raise DSLTypeError(f"`{op}` needs two numbers, got {type(a).__name__} and {type(b).__name__}")
    return {"lt": a < b, "lte": a <= b, "gt": a > b, "gte": a >= b}[op]


def evaluate(cond: Cond | Mapping[str, Any], ctx: Context) -> bool:
    cond = as_cond(cond)
    op, payload = node(cond)
    if op == "not":
        return not evaluate(payload, ctx)
    if op in ("and", "or"):
        if not payload:
            raise DSLError(f"`{op}` needs at least one operand")
        decisive = op == "or"  # the value that settles the result
        missing: MissingData | None = None
        for c in payload:
            try:
                if evaluate(c, ctx) is decisive:
                    return decisive
            except MissingData as e:
                missing = missing or e
        if missing:
            raise missing
        return not decisive
    if len(payload) != 2:
        raise DSLError(f"`{op}` takes exactly two operands, got {len(payload)}")
    a, b = resolve(payload[0], ctx), resolve(payload[1], ctx)
    if op == "in":
        if not isinstance(b, list):
            raise DSLTypeError("`in` needs a list as its second operand")
        return any(_number(a) == _number(x) and a == x for x in b)
    return _compare(op, a, b)
