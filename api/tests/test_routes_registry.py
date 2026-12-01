"""WS3: which routes main.py registers, and that every one of them except /health sits behind X-API-Key."""

from __future__ import annotations

import re
from dataclasses import replace

from fastapi.testclient import TestClient

from app import main

# routes owned by other workstreams that main.py mounts with include_router (docs/TEAM.md)
WS4_ROUTES = {("post", "/api/v1/replay"), ("get", "/api/v1/alerts"), ("get", "/api/v1/complaint-clusters"),
              ("post", "/api/v1/faults"), ("get", "/api/v1/faults/{fault_id}/result")}
WS1_ROUTES = {("post", "/api/v1/rehearsals"), ("get", "/api/v1/rehearsals/{rehearsal_id}/report"),
              ("get", "/api/v1/rulesets/{ruleset_id}")}


def _routes() -> set[tuple[str, str]]:
    return {(m, p) for p, ops in main.app.openapi()["paths"].items() for m in ops}


def test_ws1_and_ws4_routes_are_registered():
    assert WS4_ROUTES | WS1_ROUTES <= _routes()


def test_no_ws1_or_ws4_route_left_on_the_mock_table():
    assert not [p for p, (_, owner) in main._MOCK_GET.items() if owner in ("WS1", "WS4")]


def test_every_route_but_health_needs_the_api_key(monkeypatch):
    monkeypatch.setattr(main, "settings", replace(main.settings, api_key="k-test"))
    c = TestClient(main.app)
    for method, path in sorted(_routes()):
        url = re.sub(r"\{[^}]+\}", "x", path)
        status = c.request(method.upper(), url).status_code
        if path in main.OPEN_PATHS:
            assert status != 401, path
        else:
            assert status == 401, f"{method.upper()} {path} answered {status} without X-API-Key"
