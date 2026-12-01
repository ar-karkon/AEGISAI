"""WS3: migrations, models round-trip, audit hash chain, job queue, API auth — on a real Postgres."""

from __future__ import annotations

import threading
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError

from app import audit, db, main, models, schemas, worker
from app.db import get_session

T0 = datetime(2026, 11, 30, 21, 0, tzinfo=UTC)


# ---------------------------------------------------------------- schema

def test_migration_matches_models(pg, _migrated_db):
    command.check(_migrated_db)  # raises if models.py and the migrations disagree


def test_pgvector_and_rule_roundtrip(pg):
    rule = schemas.Rule.model_validate({
        "rule_id": "R-PRICE-BAND", "description": "قیمت هر گیگ در بازه مصوب", "severity": "block",
        "when": {"eq": ["item.kind", "standard"]},
        "assert": {"and": [{"gte": ["item.price_per_gb_irr", 10]}, {"in": ["item.channel", ["app", "web"]]}]},
        "source": {"document_id": "DOC-1", "clause_no": "3", "quote": "بند ۳"},
    })
    with get_session() as s:
        s.add(models.Document(id="DOC-1", title="بخشنامه", sha256="a" * 64))
        s.add(models.RuleSet(id="RS-1", document_id="DOC-1"))
        s.flush()
        s.add(models.Rule.from_schema("RS-1", rule))
        s.add(models.Ticket(ticket_id="T1", text_fa="بسته گران شد", created_at=T0, embedding=[0.1] * models.EMBED_DIM))
        s.add(models.Ticket(ticket_id="T2", text_fa="سلام", created_at=T0, embedding=[-0.1] * models.EMBED_DIM))
    with get_session() as s:
        got = s.scalars(select(models.Rule)).one().to_schema()
        nearest = s.scalars(select(models.Ticket).order_by(models.Ticket.embedding.cosine_distance([0.2] * models.EMBED_DIM))).first()
    assert got == rule
    assert nearest.ticket_id == "T1"


def test_event_and_alert_roundtrip(pg):
    ev = schemas.Event(event_id="E1", kind="purchase", subscriber_id="S-1", sku="DATA-48G-180D", channel="app",
                       charged_irr=12_000_000_000, occurred_at=T0, ingested_at=T0 + timedelta(seconds=3))
    al = schemas.Alert(alert_id="AL-1", title="t", metric="price_mismatch", started_at=T0, detected_at=T0, state="open",
                       severity="critical", impact_irr=5, signals=[schemas.Signal(kind="deterministic", summary="x")])
    with get_session() as s:
        s.add(models.Event.from_schema(ev, dataset="bench/S07"))
        s.add(models.Alert.from_schema(al))
    with get_session() as s:
        assert s.get(models.Event, ("bench/S07", "E1")).to_schema() == ev
        assert s.get(models.Alert, "AL-1").to_schema() == al


# ---------------------------------------------------------------- audit

def test_audit_chain_and_verify(pg):
    a = audit.write("human:sales_expert", "incident.confirm", "INC-0142", {"rank": 1, "at": T0})
    b = audit.write("model:qwen3-30b-a3b", "llm.call", "investigate", tokens_in=15200, tokens_out=3200, cost_irr=86000)
    assert a.prev_hash == audit.GENESIS and b.prev_hash == a.hash
    assert audit.verify().ok and audit.verify().entries == 2
    assert [e.hash for e in audit.recent()] == [b.hash, a.hash]


def test_audit_is_append_only_and_tamper_is_detected(pg):
    audit.write("system:test", "x.one", "A")
    audit.write("system:test", "x.two", "B")
    with pytest.raises(DBAPIError, match="append-only"), db.engine().begin() as c:
        c.execute(text("UPDATE audit_events SET cost_irr = 1"))
    with pytest.raises(DBAPIError, match="append-only"), db.engine().begin() as c:
        c.execute(text("DELETE FROM audit_events"))
    # an attacker with DDL rights disables the guard: the chain still exposes the edit
    with db.engine().begin() as c:
        c.execute(text("ALTER TABLE audit_events DISABLE TRIGGER audit_events_no_update_delete"))
        c.execute(text("UPDATE audit_events SET cost_irr = 999 WHERE seq = 1"))
        c.execute(text("ALTER TABLE audit_events ENABLE TRIGGER audit_events_no_update_delete"))
    r = audit.verify()
    assert not r.ok and r.first_bad_seq == 1


def test_audit_rejects_bad_input(pg):
    with pytest.raises(ValueError):
        audit.write("someone", "x", "y")
    with pytest.raises(ValueError):
        audit.write("system:t", "x", "y", cost_irr=1.5)
    with pytest.raises(ValueError):
        audit.write("system:t", "x", "y", at=datetime.fromisoformat("2026-01-01T00:00:00"))  # naive on purpose


def test_audit_concurrent_writers_keep_one_chain(pg):
    errors: list[Exception] = []

    def w(i: int) -> None:
        try:
            for j in range(10):
                audit.write("system:test", "x", f"{i}-{j}")
        except Exception as e:  # noqa: BLE001
            errors.append(e)

    ts = [threading.Thread(target=w, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    r = audit.verify()
    assert r.ok and r.entries == 40


def test_audit_in_caller_transaction_rolls_back(pg):
    with pytest.raises(RuntimeError), get_session() as s:
        audit.write("human:x", "ruleset.lock", "RS-1", session=s)
        raise RuntimeError("approval failed")
    assert audit.verify().entries == 0


# ---------------------------------------------------------------- jobs

def test_job_lifecycle(pg):
    jid = worker.enqueue_job("system.echo", {"result_ref": "RH-1"})
    assert worker.get_job(jid).state == schemas.JobState.queued
    assert worker.run_until_empty() == 1
    job = worker.get_job(jid)
    assert (job.state, job.result_ref, job.progress_bp, job.attempts) == (schemas.JobState.done, "RH-1", 10000, 1)
    assert audit.recent(action="job.done")[0].object_ref == jid


def test_job_retries_then_fails(pg, monkeypatch):
    monkeypatch.setattr(worker, "BACKOFF_S", (0, 0, 0))
    jid = worker.enqueue_job("system.echo", {"fail": "boom"}, max_attempts=2)
    worker.run_until_empty()
    job = worker.get_job(jid)
    assert job.state == schemas.JobState.failed and job.attempts == 2 and "boom" in job.error


def test_unknown_job_type_fails_without_retry(pg):
    jid = worker.enqueue_job("nobody.handles.this")
    worker.run_until_empty()
    assert worker.get_job(jid).state == schemas.JobState.failed


def test_skip_locked_each_job_claimed_once(pg):
    ids = {worker.enqueue_job("system.echo") for _ in range(30)}
    claimed: list[str] = []
    lock = threading.Lock()

    def w(name: str) -> None:
        while (c := worker.claim(name)) is not None:
            with lock:
                claimed.append(c[0])

    ts = [threading.Thread(target=w, args=(f"w{i}",)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(claimed) == sorted(ids)


def test_stale_running_job_is_reclaimed(pg):
    jid = worker.enqueue_job("system.echo")
    assert worker.claim("dead-worker")[0] == jid
    assert worker.claim("w2") is None  # still has a fresh heartbeat
    with get_session() as s:
        s.get(models.JobRow, jid).heartbeat_at = datetime.now(UTC) - worker.STALE_AFTER - timedelta(seconds=1)
    assert worker.claim("w2")[3] == 2


def test_stale_attempt_cannot_overwrite_reclaimed_job(pg):
    jid = worker.enqueue_job("system.echo")
    _, _, _, a1 = worker.claim("dead-worker")
    with get_session() as s:
        s.get(models.JobRow, jid).heartbeat_at = datetime.now(UTC) - worker.STALE_AFTER - timedelta(seconds=1)
    _, _, _, a2 = worker.claim("w2")
    # the first worker wakes up: its progress and outcome are ignored
    worker.JobContext(jid, a1, "dead-worker").progress(9000)
    assert worker._finish(jid, a1, "dead-worker", error="late failure") is False
    job = worker.get_job(jid)
    assert (job.state, job.worker, job.progress_bp, job.error) == (schemas.JobState.running, "w2", 0, None)
    assert worker._finish(jid, a2, "w2", result_ref="ok") is True
    assert worker.get_job(jid).state == schemas.JobState.done


# ---------------------------------------------------------------- API

def _client(monkeypatch, key: str = "k-test") -> TestClient:
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key=key, mock=False))
    return TestClient(main.app)


def test_api_key_required_except_health(pg, monkeypatch):
    c = _client(monkeypatch)
    assert c.get("/api/v1/jobs").status_code == 401
    assert c.get("/api/v1/jobs", headers={"X-API-Key": "wrong"}).status_code == 401
    assert c.get("/api/v1/jobs", headers={"X-API-Key": "k-test"}).status_code == 200
    assert c.get("/api/v1/health").status_code == 200


def test_jobs_and_audit_routes(pg, monkeypatch):
    c = _client(monkeypatch)
    h = {"X-API-Key": "k-test"}
    jid = worker.enqueue_job("system.echo")
    worker.run_until_empty()
    assert schemas.Job.model_validate(c.get(f"/api/v1/jobs/{jid}", headers=h).json()).state == schemas.JobState.done
    assert c.get("/api/v1/jobs/nope", headers=h).status_code == 404
    entries = [schemas.AuditEvent.model_validate(e) for e in c.get("/api/v1/audit", headers=h).json()]
    assert entries and entries[0].object_ref == jid
    assert c.get("/api/v1/audit/verify", headers=h).json()["ok"] is True


def test_health_reports_db_and_hides_gateway_key(pg, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, mock=False, arvan_base_url="http://127.0.0.1:9/v1",
                                                  arvan_api_key="sk-SECRET-123"))
    body = TestClient(main.app).get("/api/v1/health").json()
    svc = {s["name"]: s for s in body["services"]}
    assert svc["db"]["ok"] is True
    assert svc["arvan_gateway"]["ok"] is False and body["ok"] is False
    assert "SECRET" not in str(body) and "127.0.0.1" not in str(body)
