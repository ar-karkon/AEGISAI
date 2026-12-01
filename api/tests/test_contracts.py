import json
from pathlib import Path

from fastapi.testclient import TestClient

from app import schemas
from app.main import app

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"


def test_health():
    r = TestClient(app).get("/api/v1/health")
    assert r.status_code == 200 and r.json()["ok"] is True


def test_fixtures_match_contracts():
    pairs = {
        "document": schemas.Document, "ruleset": schemas.RuleSet, "incident": schemas.Incident,
        "rehearsal_report_buggy": schemas.RehearsalReport, "rehearsal_report_fixed": schemas.RehearsalReport,
        "proposed_test": schemas.ProposedTest, "fault_result": schemas.FaultResult, "health": schemas.Health,
    }
    for name, model in pairs.items():
        model.model_validate(json.loads((FIX / f"{name}.json").read_text(encoding="utf-8")))
    for name, model in {"alerts": schemas.Alert, "audit": schemas.AuditEvent, "jobs": schemas.Job}.items():
        for item in json.loads((FIX / f"{name}.json").read_text(encoding="utf-8")):
            model.model_validate(item)


def test_proposed_test_fixture_is_valid_regression():
    pt = schemas.ProposedTest.model_validate(json.loads((FIX / "proposed_test.json").read_text(encoding="utf-8")))
    assert pt.validation.valid
