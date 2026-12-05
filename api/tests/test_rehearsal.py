"""Rehearsal (WS1): >1000 tests; F1 and F4 block buggy, pass on fixed and normal; report; routes."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from hypothesis import given, settings
from hypothesis import strategies as st

from app.rehearsal import catalog as cat
from app.rehearsal import generate_tests, run_rehearsal, run_tests
from app.rehearsal.api import router
from app.rehearsal.ruleset_demo import demo_ruleset
from app.schemas import CatalogItem, Readiness, RehearsalReport, TestCase
from app.schemas import TestOutcome as Outcome

RS = demo_ruleset()
TESTS, UNCOVERED = generate_tests(RS)
BUNDLE_RULES = {"R-BUNDLE-PRICE", "R-PRICE-BAND"}


def _failed(results):
    return [r for r in results if r.outcome == Outcome.failed]


def test_more_than_1000_tests_all_rules_covered():
    assert len(TESTS) > 1000
    assert UNCOVERED == []
    assert len({t.test_id for t in TESTS}) == len(TESTS)
    assert {t.kind for t in TESTS} >= {"positive", "negative", "boundary"}


def test_generation_is_deterministic():
    again, _ = generate_tests(RS)
    assert [t.model_dump() for t in again] == [t.model_dump() for t in TESTS]


@pytest.mark.parametrize("version", ["normal", "fixed"])
def test_clean_versions_are_ready(version):
    rep = run_rehearsal(RS, version)
    assert rep.readiness == Readiness.ready
    assert rep.counts[Outcome.passed] == len(TESTS)
    assert rep.failures == []


def test_f1_blocks_buggy():
    rep = run_rehearsal(RS, "buggy", faults=["F1"])
    assert rep.readiness == Readiness.blocked
    bundle = [f for f in rep.failures if f.rule_id == "R-BUNDLE-PRICE" and f.expected == 1150000]
    assert bundle and all(f.actual == 115000 and f.delta_irr == -1035000 for f in bundle)
    assert bundle[0].source.clause_no == "3"
    # every failure is about the bundle whose price lost a zero
    by_id = {t.test_id: t for t in TESTS}
    assert all(by_id[f.test_id].scope.get("sku") == "DATA-48G-180D" for f in rep.failures)


def test_f4_blocks_buggy():
    rep = run_rehearsal(RS, "buggy", faults=["F4"])
    assert rep.readiness == Readiness.blocked
    assert {f.rule_id for f in rep.failures} == {"R-PAYMENT-ONCE"}
    assert all(f.actual == 2 * f.expected for f in rep.failures)  # second callback debited again
    assert rep.estimated_delta_irr > 0


@pytest.mark.parametrize("family,rule", [("F3", "R-RENEWAL-PRICE"), ("F5", "R-TARIFF-ALL-CHANNELS")])
def test_other_families_fail_only_their_rule(family, rule):
    rep = run_rehearsal(RS, "buggy", faults=[family])
    assert rep.readiness == Readiness.blocked
    assert {f.rule_id for f in rep.failures} == {rule}


def test_default_buggy_has_every_family_the_circular_covers():
    rep = run_rehearsal(RS, "buggy")
    assert {f.rule_id for f in rep.failures} == {r.rule_id for r in RS.rules} - {"R-DOMESTIC-RATE"}


def test_f2_escapes_the_circular_and_memory_stops_it():
    """Clause 5 covers REGISTERED services; a new one the operator never registered is outside it (PLAN: F2 is found
    after launch). The incident's general test — every ELIGIBLE service — then stops the next campaign."""
    rep = run_rehearsal(RS, "buggy", faults=["F2"])
    assert rep.readiness == Readiness.ready and rep.failures == []
    general = TestCase(test_id="T-INC-F2", title="هر سرویس داخلی مشمول با ضریب مصوب", origin="incident", origin_ref="INC-F2",
                       kind="regression", given={"services": cat.services_payload()},
                       when={"action": "usage", "service_id": "DS-MSG-NEW", "volume_mb": 63, "at": cat.LAUNCH_AT.isoformat()},
                       expect={"and": [{"in": ["event.service_id", "registry.domestic"]}, {"eq": ["charge.rate", "tariff.domestic_rate"]}]})
    again = run_rehearsal(RS, "buggy", faults=["F2"], memory_tests=[general])
    assert again.readiness == Readiness.blocked and [f.test_id for f in again.failures] == ["T-INC-F2"]
    assert run_rehearsal(RS, "fixed", memory_tests=[general]).readiness == Readiness.ready


def test_report_counts_and_duration_are_measured():
    rep = run_rehearsal(RS, "buggy", faults=["F1"])
    assert sum(rep.counts.values()) == len(TESTS)
    assert rep.counts[Outcome.failed] == len(rep.failures)
    assert rep.duration_ms is not None and rep.duration_ms >= 0
    RehearsalReport.model_validate(rep.model_dump(mode="json"))


def test_run_tests_public_interface_and_incident_test():
    """The shape WS2 uses: a regression test from an incident, validated on three versions."""
    test = TestCase(test_id="T-INC-1", title="duplicate callback", origin="incident", origin_ref="INC-1", kind="regression",
                    given={"item": cat.INCIDENT_SKU.model_dump(mode="json")},
                    when={"action": "payment", "callbacks": 2, "channel": "app", "at": cat.LAUNCH_AT.isoformat()},
                    expect={"eq": ["charge.debits", 1]})
    outcome = {v: run_tests([test], v)[0].outcome for v in ("buggy", "fixed", "normal")}
    assert outcome == {"buggy": Outcome.failed, "fixed": Outcome.passed, "normal": Outcome.passed}
    rep = run_rehearsal(RS, "fixed", memory_tests=[test])
    assert rep.memory_tests_run == 1 and rep.readiness == Readiness.ready


def test_bad_cases_become_error_or_unknown():
    base = {"test_id": "T-X", "title": "x", "origin": "rule", "origin_ref": "R-X",
            "given": {"item": cat.INCIDENT_SKU.model_dump(mode="json")}}
    bad_action = TestCase(**base, when={"action": "teleport"}, expect={"eq": ["item.kind", "standard"]})
    bad_field = TestCase(**base, when={"action": "price", "channel": "app", "at": cat.LAUNCH_AT.isoformat()},
                         expect={"eq": ["item.colour", "red"]})
    missing = TestCase(**base, when={"action": "price", "channel": "app", "at": cat.LAUNCH_AT.isoformat()},
                       expect={"eq": ["event.service_id", "DS-MSG-A"]})
    out = [r.outcome for r in run_tests([bad_action, bad_field, missing], "normal")]
    assert out == [Outcome.error, Outcome.error, Outcome.unknown]


@settings(max_examples=40, deadline=None)
@given(st.integers(min_value=1, max_value=10**6), st.integers(min_value=1, max_value=365), st.integers(min_value=1, max_value=10**9),
       st.sampled_from(cat.CHANNELS))
def test_any_item_passes_its_price_test_on_normal(mb, days, price, channel):
    item = CatalogItem(sku="ANY", operator="ایرانسل", name_fa="x", data_mb=mb, days=days, price_irr=price)
    test = TestCase(test_id="T-H", title="h", origin="rule", origin_ref="R-H", given={"item": item.model_dump(mode="json")},
                    when={"action": "price", "channel": channel, "at": cat.LAUNCH_AT.isoformat()},
                    expect={"eq": ["item.price_irr", "tariff.price_irr"]})
    assert run_tests([test], "normal")[0].outcome == Outcome.passed
    assert run_tests([test], "buggy")[0].outcome == Outcome.passed  # not the F1 target, no tariff change


# ---------------------------------------------------------------- routes

@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_post_and_get_report(client):
    r = client.post("/api/v1/rehearsals", json={"sut_version": "buggy", "faults": ["F1"]})
    assert r.status_code == 201
    job = r.json()
    assert job["state"] == "done" and job["result_ref"]
    rep = client.get(f"/api/v1/rehearsals/{job['result_ref']}/report").json()
    assert rep["readiness"] == "blocked" and rep["sut_version"] == "buggy"
    ok = client.post("/api/v1/rehearsals", json={"sut_version": "fixed"}).json()
    assert client.get(f"/api/v1/rehearsals/{ok['result_ref']}/report").json()["readiness"] == "ready"


def test_route_errors(client):
    assert client.get("/api/v1/rehearsals/RH-nope/report").status_code == 404
    assert client.post("/api/v1/rehearsals", json={"ruleset_id": "RS-404"}).status_code == 404
    assert client.post("/api/v1/rehearsals", json={"sut_version": "fixed", "faults": ["F1"]}).status_code == 422


def test_mounted_on_the_real_app():
    from app.main import app
    c = TestClient(app)
    job = c.post("/api/v1/rehearsals", json={"sut_version": "buggy", "faults": ["F1"]}).json()
    assert c.get(f"/api/v1/rehearsals/{job['result_ref']}/report").json()["readiness"] == "blocked"


def test_mock_mode_serves_fixture_for_unknown_id(client, monkeypatch):
    from dataclasses import replace

    from app.rehearsal import api as rehearsal_api
    monkeypatch.setattr(rehearsal_api, "settings", replace(rehearsal_api.settings, mock=True))
    assert client.get("/api/v1/rehearsals/RH-9131/report").json()["rehearsal_id"] == "RH-9131"


def test_every_demo_rule_quotes_a_real_clause():
    from pathlib import Path

    from app.schemas import Document

    doc = Document.model_validate_json((Path(__file__).resolve().parents[2] / "contracts/fixtures/document.json").read_text(encoding="utf-8"))
    clauses = {c.no: c.text for c in doc.clauses}
    for rule in RS.rules:
        assert rule.source.document_id == doc.id
        assert rule.source.clause_no in clauses, rule.rule_id
        assert rule.source.quote and rule.source.quote in clauses[rule.source.clause_no], rule.rule_id


def test_a_ruleset_that_builds_no_test_is_not_ready():
    """A model-extracted rule the generator cannot turn into a test (2026-12-05, `event.kind == "campaign"`):
    zero tests ran, so the report must not say «ready to launch»."""
    rs = demo_ruleset()
    rs = rs.model_copy(update={"rules": []})
    report = run_rehearsal(rs, "normal")
    assert sum(report.counts.values()) == 0
    assert report.readiness == Readiness.blocked
