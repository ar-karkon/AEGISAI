"""Run tests against a SUT version and build the launch-readiness report.

For every test:  expected = oracle(...)  vs  actual = sut(version, ...)  (docs/PLAN.md «پیش‌آزمون»).

Outcome
- pass:    actual == expected AND the test's `expect` condition holds on the context built from the SUT's
           output (item.price_irr := price the system sells at, charge.* := what it did); or the case is
           outside the rule's scope at run time (`when.applies_if` false on the run's context).
- fail:    otherwise.
- unknown: the oracle cannot decide or `expect` needs a field the case does not have.
- error:   the SUT or the case itself raised (malformed rule, unknown action...).

`run_tests(tests, sut_version)` is the public interface for WS2 (incident tests) and WS4.
`run_rehearsal(ruleset, sut_version)` generates the tests, runs them and returns a RehearsalReport
whose `duration_ms` is measured with a monotonic clock.

Readiness is `blocked` when a test of a `block` rule (or any regression test from memory) fails or
errors. `estimated_delta_irr` = sum of |actual - expected| over failing POSITIVE price/sale/payment
tests: one sale per real catalog item and channel — a per-sale discrepancy, not a volume forecast.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sim import oracle
from sim.sut import SalesSystem, make_sut

from app.rules import DSLError, MissingData, evaluate
from app.schemas import (
    CatalogItem,
    Event,
    FaultFamily,
    Readiness,
    RehearsalReport,
    RuleSet,
    RuleStatus,
    Severity,
    SutVersion,
    TestCase,
    TestOutcome,
    TestResult,
)

from .generator import generate_tests


class _Unknown(Exception):
    pass


def _at(when: dict) -> datetime:
    return datetime.fromisoformat(when["at"])


def _item_ns(item: CatalogItem, price: int) -> dict[str, Any]:
    d = item.model_dump(mode="json")
    d["price_irr"] = price
    d["price_per_gb_irr"] = price * 1024 // item.data_mb if item.data_mb else None
    return d


def _price(t: TestCase, sut: SalesSystem) -> tuple[Any, Any, int | None, dict]:
    item = CatalogItem.model_validate(t.given["item"])
    at = _at(t.when)
    actual = sut.price(item, t.when.get("channel"), at)
    expected = oracle.price(item, at)
    ctx = {"item": _item_ns(item, actual), "band": t.given.get("band") or {},
           "tariff": {"price_irr": expected, "changed": oracle.tariff_change(item, at) is not None},
           "event": {"channel": t.when.get("channel")}}
    return expected, actual, actual - expected, ctx


def _sale(t: TestCase, sut: SalesSystem) -> tuple[Any, Any, int | None, dict]:
    item = CatalogItem.model_validate(t.given["item"])
    w = t.when
    fp_bp = int((t.given.get("campaign") or {}).get("first_purchase_discount_bp", 0))
    ev = Event(event_id=f"{t.test_id}-sale", kind=w["kind"], subscriber_id="SUB-TEST", sku=item.sku, channel=w.get("channel"),
               occurred_at=_at(w), ingested_at=_at(w))
    actual = sut.charge(ev, item=item, first_purchase=bool(w.get("first_purchase")), early_renewal=bool(w.get("early")),
                        first_purchase_discount_bp=fp_bp).amount_irr
    expected = oracle.expected(ev, item=item, first_purchase=bool(w.get("first_purchase")), first_purchase_discount_bp=fp_bp).amount_irr
    ctx = {"item": _item_ns(item, item.price_irr), "charge": {"amount_irr": actual},
           "tariff": {"price_irr": oracle.price(item, _at(w))},
           "event": {"kind": w["kind"], "early_renewal": bool(w.get("early")), "first_purchase": bool(w.get("first_purchase")),
                     "channel": w.get("channel")}}
    return expected, actual, None if expected is None else actual - expected, ctx


def _usage(t: TestCase, sut: SalesSystem) -> tuple[Any, Any, int | None, dict]:
    w = t.when
    at = _at(w)
    services = {s["service_id"]: s for s in t.given.get("services", [])}
    for s in services.values():  # the launch step: services go live and are registered
        sut.register_service(s["service_id"], s["group"], datetime.fromisoformat(s["launched_at"]))
    sid = w.get("service_id")
    ev = Event(event_id=f"{t.test_id}-use", kind="usage", subscriber_id="SUB-TEST", service_id=sid, volume_mb=w["volume_mb"],
               occurred_at=at, ingested_at=at)
    got = sut.charge(ev)
    group = services[sid]["group"] if sid in services else None
    exp = oracle.expected(ev, service_group=group)
    eligible = [i for i, s in services.items() if oracle.eligible_ratio(s["group"], at)]
    ctx = {"event": {"kind": "usage", "service_id": sid, "volume_mb": w["volume_mb"]},
           "charge": {"charged_mb": got.charged_mb, "rate": got.rate},
           "registry": {"domestic": eligible, "registered": sut.registered(at)}, "tariff": {"domestic_rate": exp.rate}}
    return exp.charged_mb, got.charged_mb, None, ctx


def _payment(t: TestCase, sut: SalesSystem) -> tuple[Any, Any, int | None, dict]:
    item = CatalogItem.model_validate(t.given["item"])
    w = t.when
    at = _at(w)
    pid = f"PAY-{t.test_id}"
    sale = Event(event_id=f"{t.test_id}-sale", kind="purchase", subscriber_id="SUB-TEST", sku=item.sku, channel=w.get("channel"),
                 occurred_at=at, ingested_at=at, payment_id=pid)
    sut.charge(sale, item=item)
    got = None
    for k in range(int(w["callbacks"])):
        cb = Event(event_id=f"{t.test_id}-cb{k}", kind="payment_callback", subscriber_id="SUB-TEST", sku=item.sku,
                   occurred_at=at, ingested_at=at, payment_id=pid)
        got = sut.charge(cb)
    if got is None:
        raise _Unknown("no callback delivered")
    exp = oracle.expected(cb, sale_irr=oracle.sale_amount(item, at, kind="purchase", first_purchase=False))
    ctx = {"event": {"kind": "payment_callback", "payment_id": pid, "channel": w.get("channel")},
           "charge": {"debits": got.debits, "debit_total_irr": got.debit_total_irr}, "item": _item_ns(item, item.price_irr)}
    return exp.debit_total_irr, got.debit_total_irr, got.debit_total_irr - exp.debit_total_irr, ctx


ACTIONS = {"price": _price, "sale": _sale, "usage": _usage, "payment": _payment}


def run_one(t: TestCase, sut: SalesSystem, ruleset: RuleSet | None = None) -> TestResult:
    rule = next((r for r in ruleset.rules if r.rule_id == t.origin_ref), None) if ruleset else None
    base = {"test_id": t.test_id, "rule_id": t.origin_ref if t.origin == "rule" else None, "source": rule.source if rule else None}
    try:
        action = ACTIONS[t.when.get("action", "")]
    except KeyError:
        return TestResult(**base, outcome=TestOutcome.error, actual=f"unknown action {t.when.get('action')!r}")
    try:
        expected, actual, delta, ctx = action(t, sut)
        if expected is None:
            return TestResult(**base, outcome=TestOutcome.unknown, actual=actual)
        if "applies_if" in t.when and not evaluate(t.when["applies_if"], ctx):
            # outside the rule's scope at run time (e.g. a service the operator never registered): nothing to check
            return TestResult(**base, outcome=TestOutcome.passed, expected=expected, actual=actual)
        holds = evaluate(t.expect, ctx)
    except (MissingData, _Unknown) as e:
        return TestResult(**base, outcome=TestOutcome.unknown, expected=None, actual=f"missing: {e}")
    except (DSLError, ValueError, KeyError, TypeError) as e:
        return TestResult(**base, outcome=TestOutcome.error, actual=f"{type(e).__name__}: {e}")
    ok = holds and actual == expected
    return TestResult(**base, outcome=TestOutcome.passed if ok else TestOutcome.failed, expected=expected, actual=actual, delta_irr=delta)


def run_tests(tests: Iterable[TestCase], sut_version: SutVersion | str, *, faults: Iterable[FaultFamily | str] | None = None,
              ruleset: RuleSet | None = None) -> list[TestResult]:
    """Run each test on a fresh instance of the SUT version (no state leaks between tests)."""
    faults = list(faults) if faults is not None else None
    return [run_one(t, make_sut(sut_version, faults), ruleset) for t in tests]


def run_rehearsal(ruleset: RuleSet, sut_version: SutVersion | str, *, faults: Iterable[FaultFamily | str] | None = None,
                  memory_tests: Iterable[TestCase] = (), seed: int = 42, rehearsal_id: str | None = None) -> RehearsalReport:
    return rehearse(ruleset, sut_version, faults=faults, memory_tests=memory_tests, seed=seed, rehearsal_id=rehearsal_id)[0]


def rehearse(ruleset: RuleSet, sut_version: SutVersion | str, *, faults: Iterable[FaultFamily | str] | None = None,
             memory_tests: Iterable[TestCase] = (), seed: int = 42,
             rehearsal_id: str | None = None) -> tuple[RehearsalReport, list[TestResult]]:
    """Generate, run and report; also returns every TestResult (stored in `test_runs`)."""
    started = time.perf_counter()
    tests, uncovered = generate_tests(ruleset, seed)
    memory = list(memory_tests)
    results = run_tests([*tests, *memory], sut_version, faults=faults, ruleset=ruleset)
    by_id = {t.test_id: t for t in [*tests, *memory]}
    severity = {r.rule_id: r.severity for r in ruleset.rules}

    counts = {o: 0 for o in TestOutcome}
    for r in results:
        counts[r.outcome] += 1
    bad = [r for r in results if r.outcome in (TestOutcome.failed, TestOutcome.error)]

    def blocking(r: TestResult) -> bool:
        t = by_id[r.test_id]
        return t.origin == "incident" or severity.get(t.origin_ref) == Severity.block

    delta = [abs(r.delta_irr) for r in bad if r.delta_irr is not None and by_id[r.test_id].kind == "positive"]
    report = RehearsalReport(
        rehearsal_id=rehearsal_id or f"RH-{uuid.uuid4().hex[:8]}",
        ruleset_id=ruleset.id,
        sut_version=SutVersion(sut_version),
        # a ruleset none of whose rules produced a test has checked nothing: that is not «ready to launch»
        readiness=Readiness.blocked if not results or any(blocking(r) for r in bad) else Readiness.ready,
        counts=counts,
        failures=bad,
        uncovered_rules=uncovered,
        unresolved_clauses=sorted({r.source.clause_no for r in ruleset.rules if r.status == RuleStatus.unresolved}),
        estimated_delta_irr=sum(delta) if bad else 0,
        memory_tests_run=len(memory),
        duration_ms=round((time.perf_counter() - started) * 1000),
    )
    return report, results
