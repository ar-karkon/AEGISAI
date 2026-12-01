"""WS1 on WS3's platform: stored rehearsals, test_runs, audit, queued runs, demo seeder, memory tests."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app import audit, models, worker
from app.db import get_session
from app.memory import store as ws2_store
from app.rehearsal import catalog as cat
from app.rehearsal import demo_seed, service
from app.rehearsal import jobs as _jobs  # noqa: F401 - registers the rehearsal.run handler
from app.rehearsal.api import router
from app.rehearsal.ruleset_demo import DEMO_RULESET_ID, demo_ruleset
from app.rehearsal.store import DbBackend, MemoryBackend, set_backend
from app.schemas import JobState, Readiness, TestCase
from app.schemas import TestOutcome as Outcome

N_TESTS = 1704  # generated for RS-07-DEMO (tests/test_rehearsal.py checks the generator)

DUP_CALLBACK = TestCase(test_id="T-INC-F4", title="duplicate callback", origin="incident", origin_ref="INC-F4", kind="regression",
                        given={"item": cat.INCIDENT_SKU.model_dump(mode="json")},
                        when={"action": "payment", "callbacks": 2, "channel": "app", "at": cat.LAUNCH_AT.isoformat()},
                        expect={"eq": ["charge.debits", 1]})


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


@pytest.fixture
def db(pg):
    set_backend(DbBackend())
    ws2_store.set_store(ws2_store.MemoryStore())
    yield
    set_backend(None)
    ws2_store.set_store(None)


@pytest.fixture
def mem():
    set_backend(MemoryBackend())
    ws2_store.set_store(ws2_store.MemoryStore())
    yield
    set_backend(None)
    ws2_store.set_store(None)


def test_inline_run_is_stored(db, client):
    job = client.post("/api/v1/rehearsals", json={"sut_version": "buggy", "faults": ["F1"]}).json()
    rid = job["result_ref"]
    assert job["state"] == "done" and worker.get_job(job["job_id"]).result_ref == rid
    rep = client.get(f"/api/v1/rehearsals/{rid}/report").json()
    assert rep["readiness"] == "blocked" and rep["ruleset_id"] == DEMO_RULESET_ID
    with get_session() as s:
        row = s.get(models.Rehearsal, rid)
        assert row.readiness == "blocked" and row.finished_at is not None
        assert s.scalar(select(func.count()).select_from(models.TestRun).where(models.TestRun.rehearsal_id == rid)) == N_TESTS
        assert s.get(models.RuleSet, DEMO_RULESET_ID) is not None  # stored on first use
    done = audit.recent(5, action="rehearsal.done", object_ref=rid)
    assert done and done[0].detail["counts"]["fail"] == rep["counts"]["fail"]
    assert audit.verify().ok
    failed = client.get(f"/api/v1/rehearsals/{rid}/results", params={"outcome": "fail", "rule_id": "R-BUNDLE-PRICE"}).json()
    positive = [r for r in failed if "-P-" in r["test_id"]]
    assert positive and all(r["actual"] == 115000 and r["delta_irr"] == -1035000 for r in positive)


def test_queued_run_on_the_worker(db, client):
    job = client.post("/api/v1/rehearsals", json={"sut_version": "fixed", "queue": True}).json()
    assert job["state"] == "queued" and job["type"] == "rehearsal.run"
    with get_session() as s:
        pending = s.scalars(select(models.Rehearsal)).one()
    assert client.get(f"/api/v1/rehearsals/{pending.rehearsal_id}/report").status_code == 409
    assert worker.run_until_empty() == 1
    done = worker.get_job(job["job_id"])
    assert done.state == JobState.done and done.result_ref == pending.rehearsal_id
    rep = client.get(f"/api/v1/rehearsals/{done.result_ref}/report").json()
    assert rep["readiness"] == "ready" and rep["counts"]["pass"] == N_TESTS


def test_queued_job_with_unknown_ruleset_fails_without_retry(db):
    jid = worker.enqueue_job("rehearsal.run", {"rehearsal_id": "RH-x", "ruleset_id": "RS-NOPE", "sut_version": "fixed"})
    worker.run_until_empty()
    job = worker.get_job(jid)
    assert job.state == JobState.failed and job.attempts == 1 and "RulesetNotFound" in job.error


def test_demo_seeder_is_idempotent(db):
    with get_session() as s:
        first = demo_seed.seed(s)
    with get_session() as s:
        second = demo_seed.seed(s)
        doc = s.get(models.Document, "CIRC-1405-07")
    assert "6 approved rules" in first and "placeholder" in first and "already stored" in second
    assert doc.text == "" and "هنوز بارگذاری نشده" in doc.title
    assert service.resolve_ruleset(DEMO_RULESET_ID) == demo_ruleset()


def test_memory_tests_run_in_every_rehearsal(mem, client):
    s = ws2_store.get_store()
    s.tests["T-INC-F4"] = (DUP_CALLBACK, 1, 0)  # active, approved incident test in WS2's memory
    s.tests["T-DRAFT"] = (DUP_CALLBACK.model_copy(update={"test_id": "T-DRAFT", "status": "needs_review"}), 1, 1)
    assert [t.test_id for t in service.memory_tests()] == ["T-INC-F4"]

    ok = client.get(f"/api/v1/rehearsals/{client.post('/api/v1/rehearsals', json={'sut_version': 'fixed'}).json()['result_ref']}/report").json()
    assert ok["memory_tests_run"] == 1 and ok["readiness"] == "ready"
    # the same family on the next campaign: the memory test alone stops it
    bad = client.post("/api/v1/rehearsals", json={"sut_version": "buggy", "faults": ["F4"]}).json()
    rep = client.get(f"/api/v1/rehearsals/{bad['result_ref']}/report").json()
    assert rep["readiness"] == "blocked"
    assert any(f["test_id"] == "T-INC-F4" and f["rule_id"] is None for f in rep["failures"])


def test_without_database_queue_flag_runs_inline(mem, client):
    job = client.post("/api/v1/rehearsals", json={"sut_version": "normal", "queue": True}).json()
    assert job["state"] == "done"
    res = client.get(f"/api/v1/rehearsals/{job['result_ref']}/results", params={"limit": 5000}).json()
    assert len(res) == N_TESTS and {r["outcome"] for r in res} == {Outcome.passed.value}


def test_inline_ruleset_validated(mem, client):
    bad = demo_ruleset().model_dump(mode="json", by_alias=True)
    bad["rules"][0]["assert"] = {"eq": ["item.colour", "red"]}
    assert client.post("/api/v1/rehearsals", json={"ruleset": bad}).status_code == 422
    assert Readiness.ready.value == client.get(
        f"/api/v1/rehearsals/{client.post('/api/v1/rehearsals', json={'sut_version': 'fixed', 'ruleset': demo_ruleset().model_dump(mode='json', by_alias=True)}).json()['result_ref']}/report"
    ).json()["readiness"]


def test_worker_process_runs_the_rehearsal_job(db, client):
    """`python -m app.worker --once`, as compose runs it, finds the handlers (regression: __main__ vs app.worker)."""
    import os
    import subprocess
    import sys

    from conftest import TEST_DB_URL

    job = client.post("/api/v1/rehearsals", json={"sut_version": "buggy", "faults": ["F4"], "queue": True}).json()
    api_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {**os.environ, "DATABASE_URL": TEST_DB_URL, "PYTHONPATH": os.pathsep.join([api_dir, os.path.dirname(api_dir)])}
    subprocess.run([sys.executable, "-m", "app.worker", "--once"], check=True, env=env, capture_output=True, timeout=120, cwd=api_dir)
    done = worker.get_job(job["job_id"])
    assert done.state == JobState.done, done.error
    assert client.get(f"/api/v1/rehearsals/{done.result_ref}/report").json()["readiness"] == "blocked"
