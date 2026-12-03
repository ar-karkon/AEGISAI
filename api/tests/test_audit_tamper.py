"""ع-۲۳: tampering with any single audit row turns `audit.verify()` and GET /audit/verify red.

The append-only trigger is disabled the way an attacker with DDL rights would; the hash chain must still expose it.
"""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app import audit, db, main

GUARD = "audit_events_no_update_delete"


def _raw(*sql: str) -> None:
    with db.engine().begin() as c:
        c.execute(text(f"ALTER TABLE audit_events DISABLE TRIGGER {GUARD}"))
        for q in sql:
            c.execute(text(q))
        c.execute(text(f"ALTER TABLE audit_events ENABLE TRIGGER {GUARD}"))


def _three():
    audit.write("human:sales_expert", "ruleset.lock", "RS-1", {"rules": 6})
    audit.write("model:qwen3-30b-a3b", "llm.call", "investigate", tokens_in=100, tokens_out=50, cost_irr=8600)
    audit.write("human:sales_expert", "incident.confirm", "INC-1", {"rank": 1})
    assert audit.verify().ok


@pytest.mark.parametrize(("sql", "bad_seq"), [
    ("UPDATE audit_events SET cost_irr = 0 WHERE seq = 2", 2),                                # hide what a model call cost
    ("UPDATE audit_events SET actor = 'human:admin' WHERE seq = 3", 3),                       # who approved
    ("UPDATE audit_events SET action = 'incident.reject' WHERE seq = 3", 3),
    ("UPDATE audit_events SET object_ref = 'INC-2' WHERE seq = 3", 3),
    ("UPDATE audit_events SET detail = '{\"rank\": 2}'::jsonb WHERE seq = 3", 3),
    ("UPDATE audit_events SET at = at - interval '1 day' WHERE seq = 1", 1),                  # backdate
    ("UPDATE audit_events SET tokens_in = 1 WHERE seq = 2", 2),
    ("DELETE FROM audit_events WHERE seq = 2", 3),                                            # drop a row in the middle
])
def test_any_single_edit_breaks_the_chain(pg, sql, bad_seq):
    _three()
    _raw(sql)
    r = audit.verify()
    assert not r.ok and r.first_bad_seq == bad_seq, r


def test_rehashing_one_row_still_breaks_the_next(pg):
    """An attacker who recomputes the edited row's own hash is caught by the next row's prev_hash."""
    _three()
    _raw("UPDATE audit_events SET cost_irr = 0 WHERE seq = 2")
    with db.engine().begin() as c:
        row = c.execute(text("SELECT at, actor, action, object_ref, detail, tokens_in, tokens_out, cost_irr, prev_hash "
                             "FROM audit_events WHERE seq = 2")).one()
    forged = audit.compute_hash(row.prev_hash, at=row.at, actor=row.actor, action=row.action, object_ref=row.object_ref,
                                detail=row.detail, tokens_in=row.tokens_in, tokens_out=row.tokens_out, cost_irr=row.cost_irr)
    _raw(f"UPDATE audit_events SET hash = '{forged}' WHERE seq = 2")
    r = audit.verify()
    assert not r.ok and r.first_bad_seq == 3 and "prev_hash" in r.reason


def test_dropping_the_last_row_is_not_detectable_by_the_chain_alone(pg):
    """Documented limit: truncating the tail leaves a valid shorter chain; the entry count is what reveals it."""
    _three()
    _raw("DELETE FROM audit_events WHERE seq = 3")
    r = audit.verify()
    assert r.ok and r.entries == 2


def test_verify_route_turns_red(pg, monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key="k-test", mock=False))
    c, h = TestClient(main.app), {"X-API-Key": "k-test"}
    _three()
    assert c.get("/api/v1/audit/verify", headers=h).json()["ok"] is True
    _raw("UPDATE audit_events SET cost_irr = 1 WHERE seq = 1")
    body = c.get("/api/v1/audit/verify", headers=h).json()
    assert body["ok"] is False and body["first_bad_seq"] == 1
