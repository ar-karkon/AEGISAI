"""The whole AEGIS loop through the real API (app.main), with a fake model — docs/PLAN.md acceptance criteria.

circular → clauses → extracted draft rules → expert approves and locks → >1000 tests → «one zero» (F1) and the
double charge (F4) stopped before launch, fixed version ready → F2 passes the circular's rules, is found after
launch by replay → agent case with evidence → expert confirms the cause → regression test valid on
buggy/fixed/normal → expert approves it into memory → the next campaign with the same bug is stopped before launch.

The model only proposes (rules, investigation steps, a test); every amount, verdict and validation is code.
Runs on process memory and, when Postgres answers, on WS3's tables with the worker.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from test_ws2_api import DOMESTIC, FakeModel, _result, agent_steps
from ws2_data import make_f2

from app import llm, main
from app.immune import service as immune
from app.memory import DbStore, MemoryStore, TestProposal, set_store
from app.memory.demo_circular import sample_text
from app.rehearsal.extract import ClauseProposal
from app.rehearsal.ruleset_demo import demo_ruleset
from app.rehearsal.store import DbBackend, MemoryBackend, set_backend

EXPERT = "human:pricing_expert"


class LoopModel(FakeModel):
    """Proposes, for each clause of the sample circular, the rule an expert would expect (the demo ruleset's)."""

    def __call__(self, task, messages, schema):
        if schema is ClauseProposal:
            self.calls.append(task)
            no = task.rsplit("/", 1)[1]
            rules = [r.model_dump(mode="json", by_alias=True, exclude={"status", "source", "proposed_by"}) | {
                "clause_no": r.source.clause_no, "quote": r.source.quote, "confidence_bp": 9000}
                for r in demo_ruleset().rules if r.source.clause_no == no]
            if no == "7":  # «مشترکان خاص تا پایان روز»: the model proposes something; the ambiguity keeps it unresolved
                rules = [{"rule_id": "R-SPECIAL", "description": "تخفیف ویژه مشترکان خاص", "clause_no": "7", "severity": "warn",
                          "confidence_bp": 5000, "quote": "تخفیف ویژه", "assert": {"eq": ["item.kind", "special"]}}]
            return _result(ClauseProposal.model_validate({"rules": rules}))
        if schema is TestProposal:
            self.calls.append(task)
            return _result(TestProposal.model_validate({"title": "هر سرویس داخلی مشمول با ضریب مصوب", "action": "usage",
                                                        "service_id": "DS-MSG-NEW", "volume_mb": 63, "expect": DOMESTIC}))
        return super().__call__(task, messages, schema)


@pytest.fixture(scope="module")
def f2_root(tmp_path_factory):
    return make_f2(tmp_path_factory.mktemp("loop"))


@pytest.fixture(params=["memory", "db"])
def client(request, f2_root, monkeypatch):
    if request.param == "db":
        request.getfixturevalue("pg")
        set_store(DbStore())
        set_backend(DbBackend())
    else:
        set_store(MemoryStore())
        set_backend(MemoryBackend())
        llm.set_audit_sink(lambda **kw: None)
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key="", mock=False))
    monkeypatch.setattr(immune, "DATA_ROOT", f2_root)
    model = LoopModel()
    monkeypatch.setattr(llm, "complete_json_with_usage", model)
    c = TestClient(main.app)
    c.model = model  # type: ignore[attr-defined]
    yield c
    set_store(None)
    set_backend(None)
    llm.set_audit_sink(None)


def done(c: TestClient, r) -> dict:
    """A Job answer → finished Job (runs WS3's worker in-process when the job was queued)."""
    assert r.status_code in (200, 201), r.text
    job = r.json()
    if job["state"] == "queued":
        from app import worker

        worker.load_handlers()
        worker.run_until_empty("loop-worker")
        job = c.get(f"/api/v1/jobs/{job['job_id']}").json()
    assert job["state"] == "done", job
    return job


def rehearse(c: TestClient, ruleset_id: str, version: str, faults=None) -> dict:
    job = done(c, c.post("/api/v1/rehearsals", json={"ruleset_id": ruleset_id, "sut_version": version, "faults": faults}))
    return c.get(f"/api/v1/rehearsals/{job['result_ref']}/report").json()


def test_full_loop(client):
    c = client
    doc_id, title, text = sample_text()

    # 1. circular → clauses; the model proposes rules with their source clause; ambiguity → unresolved
    assert c.post("/api/v1/documents", json={"id": doc_id, "title": title, "text": text}).status_code == 201
    rs_id = done(c, c.post(f"/api/v1/documents/{doc_id}/extract"))["result_ref"]
    draft = c.get(f"/api/v1/rulesets/{rs_id}").json()
    status = {r["rule_id"]: r["status"] for r in draft["rules"]}
    assert status.pop("R-SPECIAL") == "unresolved" and set(status.values()) == {"draft"}
    assert set(status) == {r.rule_id for r in demo_ruleset().rules}, c.get(f"/api/v1/extractions/{rs_id}").json()["rejected"]

    # nothing runs before an expert approves
    assert c.post("/api/v1/rehearsals", json={"ruleset_id": rs_id, "sut_version": "fixed"}).status_code == 409

    # 2. the expert approves; the version is locked
    locked = c.post(f"/api/v1/rulesets/{rs_id}/approve", json={"actor": EXPERT}).json()
    assert locked["locked"] and locked["locked_by"] == EXPERT
    assert c.patch(f"/api/v1/rulesets/{rs_id}/rules/R-BUNDLE-PRICE", json={"actor": EXPERT, "severity": "warn"}).status_code == 409

    # 3. rehearsal: >1000 tests; «one zero» and the double charge stop the launch; the fixed build is ready
    f1 = rehearse(c, rs_id, "buggy", ["F1"])
    assert sum(f1["counts"].values()) > 1000 and f1["readiness"] == "blocked"
    assert any(f["rule_id"] == "R-BUNDLE-PRICE" and f["expected"] == 1150000 and f["actual"] == 115000 for f in f1["failures"])
    assert rehearse(c, rs_id, "buggy", ["F4"])["readiness"] == "blocked"
    ok = rehearse(c, rs_id, "fixed")
    assert ok["readiness"] == "ready" and ok["failures"] == [] and ok["unresolved_clauses"] == ["7"]

    # 4. F2 is outside the circular's rules: it passes the rehearsal and goes live
    assert rehearse(c, rs_id, "buggy", ["F2"])["readiness"] == "ready"

    # 5. after launch: replay → alert with rial impact → investigation → expert confirms the cause
    assert c.post("/api/v1/replay", json={"dataset": "demo/F2"}).status_code in (200, 201)
    alert = next(a for a in c.get("/api/v1/alerts").json() if a["metric"] == "mismatch_rate:usage")
    assert alert["impact_irr"] and alert["impact_irr"] > 0
    c.model.agent_steps = agent_steps()
    inc_id = done(c, c.post(f"/api/v1/alerts/{alert['alert_id']}/investigate"))["result_ref"]
    inc = c.get(f"/api/v1/incidents/{inc_id}").json()
    assert "ثبت نشده" in inc["hypotheses"][0]["cause"] and inc["hypotheses"][0]["supporting"]
    assert c.post(f"/api/v1/incidents/{inc_id}/confirm", json={"rank": 1, "by": "sales_expert"}).status_code == 200

    # 6. incident → regression test, validated by the runner on all three versions; the expert approves it
    test_id = done(c, c.post(f"/api/v1/incidents/{inc_id}/propose-test"))["result_ref"]
    pt = c.get(f"/api/v1/incidents/{inc_id}/proposed-test").json()
    assert pt["validation"] | {"attempts": 0} == {"buggy": "fail", "fixed": "pass", "normal": "pass", "attempts": 0}
    assert c.post(f"/api/v1/tests/{test_id}/approve", json={"by": "sales_expert"}).json()["status"] == "active"

    # 7. the next campaign with the same bug is stopped before launch, by memory
    again = rehearse(c, rs_id, "buggy", ["F2"])
    assert again["readiness"] == "blocked" and again["memory_tests_run"] >= 1
    assert {f["test_id"] for f in again["failures"]} == {test_id}
    assert rehearse(c, rs_id, "fixed")["readiness"] == "ready"
