"""AEGIS API (FastAPI). Routes follow docs/PLAN.md, section «API و ابزارهای ایجنت».

Until a route is implemented it answers 501. With AEGIS_MOCK=1 every listed GET route
serves its fixture from contracts/fixtures/, so the web app (WS5) can be built before
the backend is finished. Owners replace the stubs with real handlers; the response
model must stay the contract in app/schemas.py.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from . import __version__
from .faults import router as faults_router
from .immune.api import router as immune_router
from .rehearsal.api import router as rehearsal_router
from .schemas import Health, ServiceHealth
from .settings import settings

FIXTURES = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"

app = FastAPI(title="AEGIS AI", version=__version__)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])


def _fixture(name: str):
    path = FIXTURES / f"{name}.json"
    if not path.exists():
        raise HTTPException(404, f"fixture {name} missing; run `make fixtures`")
    return json.loads(path.read_text(encoding="utf-8"))


def _todo(owner: str):
    raise HTTPException(501, f"not implemented yet (owner: {owner}, see docs/TEAM.md)")


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    services = [ServiceHealth(name="api", ok=True)]
    return Health(ok=True, services=services, version=__version__)


# route -> (fixture name, owning workstream). Replace each with a real handler.
_MOCK_GET = {
    "/api/v1/documents/{doc_id}": ("document", "WS2"),
    "/api/v1/rulesets/{ruleset_id}": ("ruleset", "WS1"),
    "/api/v1/incidents/{incident_id}": ("incident", "WS2"),
    "/api/v1/incidents/{incident_id}/proposed-test": ("proposed_test", "WS2"),
    "/api/v1/audit": ("audit", "WS3"),
    "/api/v1/jobs": ("jobs", "WS3"),
}


def _make(fixture: str, owner: str):
    def handler(request: Request):
        if settings.mock:
            return _fixture(fixture)
        _todo(owner)

    return handler


app.include_router(immune_router)  # WS4: /replay, /alerts, /complaint-clusters (mock mode handled inside)
app.include_router(faults_router)  # WS4: /faults (demo only, AEGIS_DEMO=1)
app.include_router(rehearsal_router)  # WS1: /rehearsals, /rehearsals/{id}/report (mock mode handled inside)

for _path, (_fx, _owner) in _MOCK_GET.items():
    app.add_api_route(_path, _make(_fx, _owner), methods=["GET"], name=_fx)
