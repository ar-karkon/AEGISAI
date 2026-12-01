"""WS2 routes end to end on a generated F2 scenario, with a fake model behind llm.complete_json_with_usage.

The full loop: circular → draft rules; F2 alert → incident; human confirms via API; incident → test
validated on buggy/fixed/normal; human approves; the confirmed incident cannot be overwritten.
Runs on the memory store and, when Postgres answers, on WS3's tables.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from ws2_data import make_f2

from app import llm
from app.agent import AgentDecision
from app.agent import api as ws2
from app.immune import service
from app.llm import LLMResult
from app.memory import DbStore, MemoryStore, TestProposal, set_store
from app.rehearsal.extract import ClauseProposal

CIRCULAR = (
    "بند ۲: قیمت هر گیگابایت بسته‌های اینترنت باید در بازه کف و سقف مصوب تعرفه باشد.\n"
    "بند ۵: ترافیک سرویس‌های داخلی ثبت‌شده با ضریب تعرفه داخلی محاسبه می‌شود.\n"
    "بند ۷: مشترکان خاص تا پایان روز از تخفیف ویژه بهره‌مند می‌شوند.\n"
)
DOMESTIC = {"and": [{"in": ["event.service_id", "registry.domestic"]}, {"eq": ["charge.rate", "tariff.domestic_rate"]}]}


def _result(value) -> LLMResult:
    return LLMResult(value=value, model="fake", tokens_in=10, tokens_out=5, cost_irr=1, latency_ms=1, calls=1, mode="json_schema")


class FakeModel:
    """Dispatches on the schema each caller asks for."""

    def __init__(self):
        self.agent_steps: list = []
        self.calls: list[str] = []

    def __call__(self, task, messages, schema):
        self.calls.append(task)
        if schema is ClauseProposal:
            no = task.rsplit("/", 1)[1]
            rules = {
                "2": [{"rule_id": "R-PRICE-BAND", "description": "قیمت هر گیگ در بازه مصوب", "clause_no": "2", "severity": "block",
                       "confidence_bp": 9000, "assert": {"and": [{"gte": ["item.price_per_gb_irr", "band.floor_per_gb_irr"]},
                                                                  {"lte": ["item.price_per_gb_irr", "band.ceiling_per_gb_irr"]}]}}],
                "5": [{"rule_id": "R-DOMESTIC-RATE", "description": "سرویس داخلی ثبت‌شده با ضریب داخلی", "clause_no": "5",
                       "severity": "block", "confidence_bp": 9000, "when": {"in": ["event.service_id", "registry.domestic"]},
                       "assert": {"eq": ["charge.rate", "tariff.domestic_rate"]}}],
                "7": [{"rule_id": "R-SPECIAL", "description": "تخفیف ویژه", "clause_no": "9", "severity": "warn",  # wrong clause
                       "confidence_bp": 5000, "assert": {"eq": ["item.kind", "special"]}}],
            }[no]
            return _result(ClauseProposal.model_validate({"rules": rules}))
        if schema is AgentDecision:
            return _result(AgentDecision.model_validate(self.agent_steps.pop(0)(messages)))
        if schema is TestProposal:
            return _result(TestProposal.model_validate({"title": "هر سرویس داخلی مشمول با ضریب مصوب", "action": "usage",
                                                        "service_id": "DS-MSG-NEW", "volume_mb": 63, "expect": DOMESTIC}))
        raise AssertionError(schema)


def _last_ev(messages, tool):
    for m in reversed(messages):
        if m["role"] == "user" and f'"tool": "{tool}"' in m["content"] and '"evidence_id"' in m["content"]:
            return json.loads(m["content"].split("\n")[-2])["evidence_id"]
    raise KeyError(tool)


def agent_steps():
    def tool(tool_name, **args):
        return lambda m: {"thought_summary": tool_name, "action": "tool", "tool": tool_name, "args": args}

    return [
        tool("domestic_service_registry", service="DS-MSG-NEW"),
        tool("query_metric", name="mismatches", group_by="service_id"),
        lambda m: {"thought_summary": "پایان", "action": "final", "hypotheses": [
            {"cause": "سرویس داخلی جدید در فهرست تعرفه ترجیحی ثبت نشده",
             "supporting": [_last_ev(m, "domestic_service_registry"), _last_ev(m, "query_metric")]},
            {"cause": "خطای ضریب در یک کانال فروش", "contradicting": [_last_ev(m, "query_metric")]},
        ]},
    ]


@pytest.fixture(scope="module")
def f2_root(tmp_path_factory):
    return make_f2(tmp_path_factory.mktemp("data"))


@pytest.fixture(params=["memory", "db"])
def client(request, f2_root, monkeypatch):
    if request.param == "db":
        request.getfixturevalue("pg")
        set_store(DbStore())
    else:
        set_store(MemoryStore())
    monkeypatch.setattr(service, "DATA_ROOT", f2_root)
    service.replay("demo/F2")
    model = FakeModel()
    monkeypatch.setattr(llm, "complete_json_with_usage", model)
    llm.set_audit_sink(lambda **kw: None) if request.param == "memory" else None
    app = FastAPI()
    app.include_router(ws2.router)
    c = TestClient(app)
    c.model = model  # type: ignore[attr-defined]
    yield c
    set_store(None)
    llm.set_audit_sink(None)


def finish(job: dict) -> dict:
    """Queued (database mode) → run WS3's worker in-process, like `python -m app.worker --once`."""
    if job["state"] != "queued":
        return job
    from app import worker
    from app.agent import jobs as _agent_jobs  # noqa: F401 - registers handlers
    from app.memory import jobs as _memory_jobs  # noqa: F401

    worker.run_until_empty("test-worker")
    return worker.get_job(job["job_id"]).model_dump(mode="json")


def test_full_loop(client):
    # 1. circular → clauses → draft rules with sources; wrong-clause proposal rejected; ambiguity unresolved
    r = client.post("/api/v1/documents", json={"id": "CIRC-T", "title": "بخشنامه آزمون", "text": CIRCULAR})
    assert r.status_code == 201
    doc = r.json()
    assert [c["no"] for c in doc["clauses"]] == ["2", "5", "7"] and doc["clauses"][2]["ambiguous_terms"]
    job = finish(client.post("/api/v1/documents/CIRC-T/extract").json())
    assert job["state"] == "done" and job["result_ref"] == "RS-CIRC-T-v1"
    ext = client.get("/api/v1/extractions/RS-CIRC-T-v1").json()
    assert {x["rule_id"] for x in ext["ruleset"]["rules"]} == {"R-PRICE-BAND", "R-DOMESTIC-RATE"}
    assert all(x["status"] == "draft" and x["source"]["document_id"] == "CIRC-T" for x in ext["ruleset"]["rules"])
    assert ext["rejected"] == [{"clause_no": "7", "rule_id": "R-SPECIAL", "reason": "wrong_clause", "detail": "cited 9"}]
    assert finish(client.post("/api/v1/documents/CIRC-T/extract").json())["result_ref"] == "RS-CIRC-T-v2"

    # 2. alert → investigation
    client.model.agent_steps = agent_steps()
    alert_id = next(a.alert_id for a in service.current().alerts if a.metric == "mismatch_rate:usage")
    inc_id = alert_id.replace("ALR-", "INC-")
    job = finish(client.post(f"/api/v1/alerts/{alert_id}/investigate").json())
    assert job["state"] == "done" and job["result_ref"] == inc_id
    inc = client.get(f"/api/v1/incidents/{inc_id}").json()
    assert inc["state"] == "investigating" and inc["confirmed_rank"] is None
    assert inc["hypotheses"][0]["verdict"] == "supported" and "ثبت نشده" in inc["hypotheses"][0]["cause"]

    # 3. no test before a human confirms; confirmation only by a human role, once
    assert client.post(f"/api/v1/incidents/{inc_id}/propose-test").status_code == 409
    assert client.post(f"/api/v1/incidents/{inc_id}/confirm", json={"rank": 1, "by": "model:qwen"}).status_code == 422
    assert client.post(f"/api/v1/incidents/{inc_id}/confirm", json={"rank": 3}).status_code == 409  # no rank 3
    r = client.post(f"/api/v1/incidents/{inc_id}/confirm", json={"rank": 1, "by": "sales_expert"})
    assert r.status_code == 200 and r.json()["state"] == "cause_confirmed" and r.json()["confirmed_by"] == "human:sales_expert"
    assert client.post(f"/api/v1/incidents/{inc_id}/confirm", json={"rank": 2}).status_code == 409

    # 4. incident → validated test
    job = finish(client.post(f"/api/v1/incidents/{inc_id}/propose-test").json())
    assert job["state"] == "done"
    test_id = job["result_ref"]
    pt = client.get(f"/api/v1/incidents/{inc_id}/proposed-test").json()
    assert pt["validation"] == {"buggy": "fail", "fixed": "pass", "normal": "pass", "attempts": 1}
    assert pt["test"]["status"] == "draft" and pt["test"]["test_id"] == test_id

    # 5. human approves → memory; incident moves on; a re-investigation cannot overwrite it
    r = client.post(f"/api/v1/tests/{test_id}/approve", json={"by": "sales_expert"})
    assert r.status_code == 200 and r.json()["status"] == "active" and r.json()["approved_by"] == "human:sales_expert"
    assert client.post(f"/api/v1/tests/{test_id}/approve", json={}).status_code == 409
    assert client.get(f"/api/v1/incidents/{inc_id}").json()["state"] == "test_created"
    client.model.agent_steps = agent_steps()
    assert client.post(f"/api/v1/alerts/{alert_id}/investigate").status_code == 409


def test_errors(client):
    assert client.get("/api/v1/incidents/INC-404").status_code == 404
    assert client.post("/api/v1/alerts/ALR-9999/investigate").status_code == 404
    assert client.post("/api/v1/alerts/DROP-TABLE/investigate").status_code == 422
    assert client.post("/api/v1/documents/NOPE/extract").status_code == 404
    assert client.post("/api/v1/tests/T-404/approve", json={}).status_code == 404
    assert client.post("/api/v1/documents", json={"id": "X", "title": "t", "text": "   "}).status_code == 422
    assert client.post("/api/v1/documents", json={"id": "../x", "title": "t", "text": "بند ۱: متن"}).status_code == 422


def test_mock_mode_serves_fixtures_for_unknown_ids(client, monkeypatch):
    monkeypatch.setattr(ws2, "settings", SimpleNamespace(mock=True))
    assert client.get("/api/v1/incidents/INC-0142").json()["incident_id"] == "INC-0142"
    assert client.get("/api/v1/incidents/INC-0142/proposed-test").json()["test"]["test_id"] == "T-1248"
    assert client.get("/api/v1/documents/CIRC-1405-07").json()["id"] == "CIRC-1405-07"


def test_long_calls_are_queued_when_the_database_is_there(client):
    client.post("/api/v1/documents", json={"id": "CIRC-Q", "title": "t", "text": CIRCULAR})
    job = client.post("/api/v1/documents/CIRC-Q/extract").json()
    if isinstance(ws2.get_store(), DbStore):
        assert job["state"] == "queued" and job["type"] == "document.extract"
        job = finish(job)
        assert job["state"] == "done" and job["worker"] == "test-worker" and job["progress_bp"] == 10000
    else:
        assert job["state"] == "done" and job["worker"] == "api-inline"


def test_worker_refuses_an_alert_its_replay_does_not_reproduce(client):
    if not isinstance(ws2.get_store(), DbStore):
        pytest.skip("queue path only")
    from app import worker
    from app.agent import jobs as _jobs  # noqa: F401

    fp = {"alert_id": "ALR-0001", "started_at": "2020-01-01T00:00:00+00:00", "affected_events": 1, "metric": "x"}
    jid = worker.enqueue_job("alert.investigate", {"alert_id": "ALR-0001", "dataset": "demo/F2", "until": None, "fingerprint": fp})
    worker.run_until_empty("test-worker")
    job = worker.get_job(jid)
    assert job.state.value == "failed" and "ReplayMismatch" in job.error and job.attempts == 1  # no retry
    assert ws2.get_store().get_incident("INC-0001") is None


def test_gateway_down_during_extraction_saves_nothing(client, monkeypatch):
    def down(task, messages, schema):
        raise llm.LLMError("gateway down")

    monkeypatch.setattr(llm, "complete_json_with_usage", down)
    client.post("/api/v1/documents", json={"id": "CIRC-D", "title": "t", "text": CIRCULAR})
    job = client.post("/api/v1/documents/CIRC-D/extract").json()
    if job["state"] == "queued":
        from app import worker
        from app.agent import jobs as _jobs  # noqa: F401

        worker.run_one("test-worker")  # first attempt fails and is re-queued with backoff (a retry may help)
        job = worker.get_job(job["job_id"]).model_dump(mode="json")
        assert job["state"] == "queued" and job["attempts"] == 1 and "nothing saved" in job["error"]
    else:
        assert job["state"] == "failed" and job["result_ref"] is None
    assert ws2.get_store().get_ruleset("RS-CIRC-D-v1") is None


def test_rejected_proposal_fails_the_job_without_retry(client, monkeypatch):
    inc = ws2.get_store()
    from app.schemas import Incident as IncidentModel

    base = IncidentModel.model_validate(json.loads((ws2.FIXTURES / "incident.json").read_text(encoding="utf-8")))
    inc.save_incident(base)
    inc.confirm("INC-0142", 1, "human:sales_expert")
    bad = {"title": "غلط", "action": "usage", "service_id": "DS-MSG-NEW", "volume_mb": 63, "expect": {"eq": ["charge.rate", "1/2"]}}
    monkeypatch.setattr(llm, "complete_json_with_usage", lambda t, m, s: _result(TestProposal.model_validate(bad)))
    job = finish(client.post("/api/v1/incidents/INC-0142/propose-test").json())
    assert job["state"] == "failed" and "2 repairs" in job["error"] and job["attempts"] == 1
    assert client.get("/api/v1/incidents/INC-0142/proposed-test").status_code == 404
