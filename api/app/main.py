"""AEGIS API (FastAPI). Routes follow docs/PLAN.md, section «API و ابزارهای ایجنت».

Until a route is implemented it answers 501. With AEGIS_MOCK=1 every listed GET route
serves its fixture from contracts/fixtures/, so the web app (WS5) can be built before
the backend is finished. Owners replace the stubs with real handlers; the response
model must stay the contract in app/schemas.py.

Auth: every /api/ route except /api/v1/health needs `X-API-Key: $AEGIS_API_KEY`. In production Caddy adds
the header after Basic Auth, so the key never reaches the browser. An empty AEGIS_API_KEY disables the
check (local development only; compose refuses to start the API without one).
"""

from __future__ import annotations

import hmac
import json
import time
from pathlib import Path

import httpx
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError, SQLAlchemyError

from . import __version__, audit, db, models, worker
from .agent.api import router as ws2_router
from .evaluation import router as evaluation_router
from .faults import router as faults_router
from .immune.api import router as immune_router
from .rehearsal.api import router as rehearsal_router
from .rehearsal.ruleset_demo import DEMO_RULESET_ID, demo_ruleset
from .rules.api import router as rules_router
from .schemas import AuditEvent, Health, Job, RuleSet, ServiceHealth
from .settings import settings
from .society.api import router as society_router

FIXTURES = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"

app = FastAPI(title="AEGIS AI", version=__version__)
OPEN_PATHS = {"/api/v1/health"}


@app.middleware("http")
async def require_api_key(request: Request, call_next):
    path = request.url.path
    key = settings.api_key
    if key and path.startswith("/api/") and path not in OPEN_PATHS and request.method != "OPTIONS":
        given = request.headers.get("x-api-key", "")
        if not hmac.compare_digest(given.encode(), key.encode()):
            return JSONResponse({"detail": "missing or wrong X-API-Key"}, status_code=401)
    return await call_next(request)


# added after the auth middleware so it runs first and CORS preflights never need the key
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000"], allow_methods=["*"], allow_headers=["*"])


def _fixture(name: str):
    path = FIXTURES / f"{name}.json"
    if not path.exists():
        raise HTTPException(404, f"fixture {name} پیدا نشد؛ `make fixtures` را اجرا کنید")
    return json.loads(path.read_text(encoding="utf-8"))


def _todo(owner: str):
    raise HTTPException(501, f"هنوز ساخته نشده است (مالک: {owner}، docs/TEAM.md)")


def _timed(fn) -> tuple[bool, str, int]:
    t0 = time.perf_counter()
    try:
        detail = fn() or ""
        ok = True
    except Exception as e:  # noqa: BLE001 - health reports, never raises
        ok, detail = False, f"{type(e).__name__}: {str(e).splitlines()[0][:200] if str(e) else ''}"
    return ok, detail, int((time.perf_counter() - t0) * 1000)


def check_db() -> ServiceHealth:
    ok, detail, ms = _timed(db.ping)
    return ServiceHealth(name="db", ok=ok, detail=detail, latency_ms=ms)


def check_gateway() -> ServiceHealth:
    """GET {ARVAN_BASE_URL}/models with the key. Only the status code is reported; the key never leaves this function."""
    if not settings.arvan_base_url or not settings.arvan_api_key:
        return ServiceHealth(name="arvan_gateway", ok=False, detail="ARVAN_BASE_URL or ARVAN_API_KEY not set")

    t0 = time.perf_counter()
    try:
        r = httpx.get(settings.arvan_base_url.rstrip("/") + "/models", timeout=5,
                      headers={"Authorization": f"Bearer {settings.arvan_api_key}"})
        ok, detail = r.status_code == 200, "" if r.status_code == 200 else f"HTTP {r.status_code}"
    except Exception as e:  # noqa: BLE001 - only the exception type: its text may carry the URL
        ok, detail = False, type(e).__name__
    ms = int((time.perf_counter() - t0) * 1000)
    return ServiceHealth(name="arvan_gateway", ok=ok, detail=detail, latency_ms=ms)


@app.get("/api/v1/health", response_model=Health)
def health() -> Health:
    if settings.mock:
        return Health.model_validate(_fixture("health"))
    services = [ServiceHealth(name="api", ok=True), check_db(), check_gateway()]
    return Health(ok=all(s.ok for s in services), services=services, version=__version__)


# ---------------------------------------------------------------- jobs & audit (WS3)

@app.get("/api/v1/jobs", response_model=list[Job])
def get_jobs(limit: int = Query(50, ge=1, le=500), type: str | None = None) -> list[Job]:
    if settings.mock:
        return _fixture("jobs")
    return worker.list_jobs(limit, type)


@app.get("/api/v1/jobs/{job_id}", response_model=Job)
def get_job(job_id: str) -> Job:
    if settings.mock:
        return Job.model_validate(_fixture("jobs")[0] | {"job_id": job_id})
    job = worker.get_job(job_id)
    if job is None:
        raise HTTPException(404, f"کار {job_id} پیدا نشد")
    return job


@app.get("/api/v1/audit", response_model=list[AuditEvent])
def get_audit(limit: int = Query(100, ge=1, le=1000), action: str | None = None, object_ref: str | None = None) -> list[AuditEvent]:
    """Newest first."""
    if settings.mock:
        return _fixture("audit")
    return audit.recent(limit, action, object_ref)


@app.get("/api/v1/audit/verify")
def get_audit_verify() -> dict:
    """Recompute the hash chain: {"ok": bool, "entries": n, "first_bad_seq": ..., "reason": ...}.

    ok is null when there is no chain to check (mock mode); 503 when the database does not answer."""
    if settings.mock:
        return {"ok": None, "entries": 0, "first_bad_seq": None, "reason": "در حالت داده نمونه (mock) پایگاه داده‌ای نیست؛ زنجیره بررسی نشد"}
    try:
        r = audit.verify()
    except SQLAlchemyError as e:
        raise HTTPException(503, "پایگاه داده در دسترس نیست؛ زنجیره ممیزی بررسی نشد") from e
    return {"ok": r.ok, "entries": r.entries, "first_bad_seq": r.first_bad_seq, "reason": r.reason}


# ---------------------------------------------------------------- rulesets (WS1 data, stored by WS3)

@app.get("/api/v1/rulesets/{ruleset_id}", response_model=RuleSet)
def get_ruleset(ruleset_id: str) -> RuleSet:
    """WS2's store (extracted and reviewed rulesets), then the database; the demo ruleset is served from code if not stored."""
    if settings.mock:
        return RuleSet.model_validate(_fixture("ruleset"))
    from .memory.store import get_store  # WS2's store: the database when it answers, process memory otherwise

    stored = get_store().get_ruleset(ruleset_id)
    if stored is not None:
        return stored
    try:
        with db.get_session() as s:
            row = s.get(models.RuleSet, ruleset_id)
            if row is not None:
                return row.to_schema()
    except OperationalError:  # no database: the store above was process memory
        pass
    if ruleset_id == DEMO_RULESET_ID:
        return demo_ruleset()
    raise HTTPException(404, f"قاعده‌نامه {ruleset_id} پیدا نشد")


# route -> (fixture name, owning workstream). Replace each with a real handler.
# (WS2's /documents and /incidents routes now serve their fixtures themselves in mock mode)
_MOCK_GET: dict[str, tuple[str, str]] = {}


def _make(fixture: str, owner: str):
    def handler(request: Request):
        if settings.mock:
            return _fixture(fixture)
        _todo(owner)

    return handler


app.include_router(immune_router)  # WS4: /replay, /alerts, /complaint-clusters (mock mode handled inside)
app.include_router(faults_router)  # WS4: /faults (demo only, AEGIS_DEMO=1)
app.include_router(rehearsal_router)  # WS1: /rehearsals, /rehearsals/{id}/report (mock mode handled inside)
app.include_router(rules_router)  # WS1: rule review, /rulesets/{id}/approve
app.include_router(ws2_router)  # WS2: documents, extraction, investigation, incidents, test proposal and approval
app.include_router(society_router)  # /society: synthetic-society prototype (scenario, not forecast)
app.include_router(evaluation_router)  # /evaluation: bench/out/metrics.json + eval_agent*.json, read-only (web /evaluation)

for _path, (_fx, _owner) in _MOCK_GET.items():
    app.add_api_route(_path, _make(_fx, _owner), methods=["GET"], name=_fx)
