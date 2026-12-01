"""Fault panel (WS4): demo-only routes, hidden record, scoring against the monitor."""

from dataclasses import replace

import pytest
from fastapi.testclient import TestClient

from app import faults
from app.immune import service
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA_ROOT", tmp_path)
    monkeypatch.setenv("AEGIS_DEMO", "1")
    return TestClient(app)


def test_routes_hidden_outside_demo(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "DATA_ROOT", tmp_path)
    monkeypatch.delenv("AEGIS_DEMO", raising=False)
    c = TestClient(app)
    assert c.post("/api/v1/faults", json={"family": "F2"}).status_code == 404
    assert c.get("/api/v1/faults/FX-001/result").status_code == 404


def test_inject_registry_fault_and_detect(client, tmp_path):
    r = client.post("/api/v1/faults", json={"family": "F2", "target": "DS-MSG-A"})
    assert r.status_code == 201
    inj = r.json()
    assert inj["fault_id"] == "FX-001" and inj["hidden"] and inj["phase"] == "post_launch"
    assert "DS-MSG-A" in inj["target"]

    # the scenario directory says nothing about the fault; the record sits outside it
    scen = tmp_path / "generated" / "faults" / "FX-001"
    for f in scen.iterdir():
        text = f.read_text(encoding="utf-8")
        assert "F2" not in text and "fault" not in text.lower(), f.name
    assert (tmp_path / "generated" / "faults_hidden" / "FX-001.json").exists()

    assert client.post("/api/v1/replay", json={"dataset": "faults/FX-001"}).status_code == 200
    res = client.get("/api/v1/faults/FX-001/result").json()
    assert res["detected"] is True and res["where"] == "monitor" and res["time_to_detect_s"] > 0
    assert res["correct_cause_rank"] is None  # agent (WS2) not wired yet: null, never guessed


def test_channel_target_and_ids_increment(client):
    a = client.post("/api/v1/faults", json={"family": "F5", "target": "web"}).json()
    b = client.post("/api/v1/faults", json={"family": "F4"}).json()
    assert (a["fault_id"], b["fault_id"]) == ("FX-001", "FX-002")
    assert "channel=web" in a["target"] and b["phase"] == "pre_launch"
    res = client.get("/api/v1/faults/FX-001/result").json()  # replays on demand when not current
    assert set(res) >= {"detected", "where", "time_to_detect_s"}


def test_bad_requests(client):
    assert client.post("/api/v1/faults", json={"family": "F9"}).status_code == 422
    assert client.post("/api/v1/faults", json={"family": "F1", "target": "x"}).status_code == 422
    assert client.post("/api/v1/faults", json={"family": "F5", "target": "fax"}).status_code == 422
    assert client.post("/api/v1/faults", json={"family": "F2", "target": "DS-NOPE"}).status_code == 422
    assert client.get("/api/v1/faults/../../etc/result").status_code == 404
    assert client.get("/api/v1/faults/FX-1/result").status_code == 422
    assert client.get("/api/v1/faults/FX-099/result").status_code == 404


def test_mock_mode_serves_fixture(monkeypatch):
    monkeypatch.setattr(faults, "settings", replace(faults.settings, mock=True))
    assert TestClient(app).get("/api/v1/faults/FX-001/result").json()["fault_id"] == "FX-001"
