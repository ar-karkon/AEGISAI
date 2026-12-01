"""WS3: WS1's routes as registered in app/main.py — rulesets from the database, rehearsals behind the API key."""

from __future__ import annotations

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import main, models, schemas
from app.db import get_session
from app.rehearsal.ruleset_demo import DEMO_RULESET_ID, demo_ruleset

KEY = {"X-API-Key": "k-test"}


@pytest.fixture
def client(monkeypatch) -> TestClient:
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key="k-test", mock=False))
    return TestClient(main.app)


def test_ruleset_from_database_roundtrips(pg, client):
    rs = demo_ruleset().model_copy(update={"id": "RS-DB-1", "version": 2})
    with get_session() as s:
        s.add(models.Document(id=rs.document_id, title="بخشنامه نمونه", sha256="0" * 64))
        s.flush()
        s.add(models.RuleSet.from_schema(rs))
    r = client.get("/api/v1/rulesets/RS-DB-1", headers=KEY)
    assert r.status_code == 200
    assert schemas.RuleSet.model_validate(r.json()) == rs


def test_demo_ruleset_served_until_seeded(pg, client):
    r = client.get(f"/api/v1/rulesets/{DEMO_RULESET_ID}", headers=KEY)
    assert r.status_code == 200 and schemas.RuleSet.model_validate(r.json()) == demo_ruleset()
    assert client.get("/api/v1/rulesets/RS-NOPE", headers=KEY).status_code == 404


def test_ruleset_mock_serves_fixture(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key="", mock=True))
    r = TestClient(main.app).get("/api/v1/rulesets/anything")
    assert r.status_code == 200 and r.json()["id"] == "RS-07-v3"


def test_ws1_routes_need_the_api_key(client):
    assert client.get(f"/api/v1/rulesets/{DEMO_RULESET_ID}").status_code == 401
    assert client.post("/api/v1/rehearsals", json={"sut_version": "fixed"}).status_code == 401
    assert client.get("/api/v1/rehearsals/RH-x/report").status_code == 401


def test_rehearsal_through_main_app(client):
    job = schemas.Job.model_validate(client.post("/api/v1/rehearsals", json={"sut_version": "buggy"}, headers=KEY).json())
    report = schemas.RehearsalReport.model_validate(client.get(f"/api/v1/rehearsals/{job.result_ref}/report", headers=KEY).json())
    assert report.readiness == schemas.Readiness.blocked and report.ruleset_id == DEMO_RULESET_ID
