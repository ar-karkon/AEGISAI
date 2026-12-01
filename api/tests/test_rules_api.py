"""WS1 rule review: a human edits and approves; approval locks; the locked version is what the rehearsal runs."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import main
from app.memory import store as ws2_store
from app.rehearsal.ruleset_demo import demo_ruleset
from app.rehearsal.store import MemoryBackend, set_backend
from app.schemas import RuleSet, RuleStatus

EXPERT = "human:pricing_expert"


def _draft() -> RuleSet:
    rs = demo_ruleset()
    rules = [r.model_copy(update={"status": RuleStatus.draft, "proposed_by": "model"}) for r in rs.rules]
    rules.append(rules[0].model_copy(update={"rule_id": "R-SPECIAL", "status": RuleStatus.unresolved,
                                              "source": rules[0].source.model_copy(update={"clause_no": "7", "quote": None})}))
    return rs.model_copy(update={"id": "RS-07-v4", "version": 4, "rules": rules, "locked": False, "locked_by": None})


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key="", mock=False))
    store = ws2_store.MemoryStore()
    ws2_store.set_store(store)
    set_backend(MemoryBackend())
    store.save_ruleset(_draft())
    yield TestClient(main.app)
    ws2_store.set_store(None)
    set_backend(None)


URL = "/api/v1/rulesets/RS-07-v4"


def test_get_rule(client):
    r = client.get(f"{URL}/rules/R-BUNDLE-PRICE").json()
    assert r["status"] == "draft" and r["source"]["clause_no"] == "3"
    assert client.get(f"{URL}/rules/R-NOPE").status_code == 404
    assert client.get("/api/v1/rulesets/RS-NOPE/rules/R-BUNDLE-PRICE").status_code == 404


def test_only_a_human_edits_or_approves(client):
    assert client.patch(f"{URL}/rules/R-BUNDLE-PRICE", json={"actor": "model:qwen3", "severity": "warn"}).status_code == 403
    assert client.post(f"{URL}/approve", json={"actor": "system:auto"}).status_code == 403


def test_edit_is_checked_against_the_whitelist(client):
    bad = client.patch(f"{URL}/rules/R-BUNDLE-PRICE", json={"actor": EXPERT, "assert": {"eq": ["item.prise", 1]}})
    assert bad.status_code == 422 and "item.prise" in bad.text
    ok = client.patch(f"{URL}/rules/R-BUNDLE-PRICE", json={"actor": EXPERT, "assert": {"eq": ["item.price_irr", 1150000]},
                                                          "description": "قیمت بسته ۴۸ گیگ"}).json()
    assert ok["description"] == "قیمت بسته ۴۸ گیگ" and ok["proposed_by"] == "model"  # same condition: still the model's
    rewritten = client.patch(f"{URL}/rules/R-BUNDLE-PRICE", json={"actor": EXPERT, "assert": {"gte": ["item.price_irr", 1150000]}}).json()
    assert rewritten["proposed_by"] == "human"
    assert client.patch(f"{URL}/rules/R-BUNDLE-PRICE", json={"actor": EXPERT}).status_code == 422


def test_approve_locks_and_keeps_unresolved_out(client):
    assert client.post(f"{URL}/approve", json={"actor": EXPERT, "rule_ids": ["R-SPECIAL"]}).status_code == 409
    rs = client.post(f"{URL}/approve", json={"actor": EXPERT}).json()
    assert rs["locked"] and rs["locked_by"] == EXPERT and rs["locked_at"]
    status = {r["rule_id"]: r["status"] for r in rs["rules"]}
    assert status.pop("R-SPECIAL") == "unresolved" and set(status.values()) == {"approved"}
    assert client.get(URL).json()["locked"]
    # a locked version never changes
    assert client.post(f"{URL}/approve", json={"actor": EXPERT}).status_code == 409
    assert client.patch(f"{URL}/rules/R-BUNDLE-PRICE", json={"actor": EXPERT, "severity": "warn"}).status_code == 409


def test_resolved_ambiguity_can_be_approved(client):
    client.patch(f"{URL}/rules/R-SPECIAL", json={"actor": EXPERT, "status": "draft"})
    rs = client.post(f"{URL}/approve", json={"actor": EXPERT, "rule_ids": ["R-SPECIAL", "R-BUNDLE-PRICE"]}).json()
    status = {r["rule_id"]: r["status"] for r in rs["rules"]}
    assert status["R-SPECIAL"] == "approved" and status["R-BUNDLE-PRICE"] == "approved" and status["R-PRICE-BAND"] == "draft"


def test_rule_without_source_clause_cannot_be_approved(client):
    rs = ws2_store.get_store().get_ruleset("RS-07-v4")
    rules = [rs.rules[0].model_copy(update={"source": rs.rules[0].source.model_copy(update={"clause_no": " "})}), *rs.rules[1:]]
    ws2_store.get_store().save_ruleset(rs.model_copy(update={"rules": rules}))
    assert client.post(f"{URL}/approve", json={"actor": EXPERT}).status_code == 422


def test_rehearsal_runs_only_the_approved_rules(client):
    def report(version: str) -> dict:
        job = client.post("/api/v1/rehearsals", json={"ruleset_id": "RS-07-v4", "sut_version": version, "faults": None}).json()
        return client.get(f"/api/v1/rehearsals/{job['result_ref']}/report").json()

    none = client.post("/api/v1/rehearsals", json={"ruleset_id": "RS-07-v4", "sut_version": "fixed"})
    assert none.status_code == 409 and "no approved rule" in none.text  # never a «ready» on zero tests
    client.post(f"{URL}/approve", json={"actor": EXPERT, "rule_ids": ["R-BUNDLE-PRICE"]})
    fixed = report("fixed")
    assert fixed["readiness"] == "ready" and fixed["counts"]["pass"] == 9 and fixed["ruleset_id"] == "RS-07-v4"
    assert report("buggy")["readiness"] == "blocked"
