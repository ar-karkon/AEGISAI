"""Errors a user can act on carry a Persian `detail`; the web shows it instead of a generic message (web/lib/api.ts)."""

import ast
import pathlib
import re

from fastapi.testclient import TestClient

from app.main import app

PERSIAN = re.compile(r"[؀-ۿ]")
APP = pathlib.Path(__file__).resolve().parents[1] / "app"


def test_not_found_details_are_persian():
    c = TestClient(app)
    r = c.get("/api/v1/jobs/JOB-404")
    assert r.status_code == 404 and PERSIAN.search(r.json()["detail"])
    r = c.post("/api/v1/alerts/not-an-id/investigate")
    assert r.status_code == 422 and PERSIAN.search(r.json()["detail"])


def test_every_literal_http_error_message_is_persian():
    """A literal message passed to HTTPException(status, "...") must be Persian; `str(e)` pass-throughs are exempt."""
    english = []
    for f in APP.rglob("*.py"):
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "HTTPException" and len(node.args) >= 2:
                msg = node.args[1]
                text = msg.value if isinstance(msg, ast.Constant) else "".join(
                    v.value for v in getattr(msg, "values", []) if isinstance(v, ast.Constant)) if isinstance(msg, ast.JoinedStr) else None
                if text is not None and text.strip() and not PERSIAN.search(text):
                    english.append(f"{f.relative_to(APP)}:{node.lineno}: {text!r}")
    assert english == []


def test_audit_verify_without_a_chain(monkeypatch):
    """Mock mode has no chain: ok is null with a Persian reason. A database that does not answer: 503, not a 500."""
    from dataclasses import replace

    from sqlalchemy.exc import OperationalError

    from app import audit, main

    c = TestClient(app)
    monkeypatch.setattr(main, "settings", replace(main.settings, mock=True))
    r = c.get("/api/v1/audit/verify").json()
    assert r["ok"] is None and PERSIAN.search(r["reason"])

    monkeypatch.setattr(main, "settings", replace(main.settings, mock=False))

    def down(*a, **k):
        raise OperationalError("SELECT 1", {}, Exception("refused"))

    monkeypatch.setattr(audit, "verify", down)
    r = c.get("/api/v1/audit/verify")
    assert r.status_code == 503 and PERSIAN.search(r.json()["detail"])
