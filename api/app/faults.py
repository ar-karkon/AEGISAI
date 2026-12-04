"""Fault-injection panel («خطا را خودتان بسازید») — WS4. Demo only: every route answers 404 unless AEGIS_DEMO=1.

POST /api/v1/faults                 a person picks a fault family (and optionally a target); a new
                                    scenario is generated with that fault at a time AEGIS is not told
GET  /api/v1/faults/{id}/result     after the replay: was it found, where, and how long it took

The fault record (family, target, start time) is written to a hidden directory next to — never
inside — the scenario directory. Detection code (app/immune) cannot reach it: it only opens
`data/generated/faults/<id>/`, and that directory holds nothing about the fault.

Not yet wired (null in the result, never guessed):
- pre-launch detection by rehearsal (WS1 `rehearsal.run_tests`) for F1/F4/F5;
- `correct_cause_rank` from the investigation agent (WS2).
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

from app import schemas
from app.settings import settings

from .immune import service

router = APIRouter(prefix="/api/v1/faults", tags=["faults"])
_LOCK = threading.Lock()
_ID = re.compile(r"^FX-\d{3,6}$")
# which request field becomes which generator override
_TARGET_KEY = {schemas.FaultFamily.F2: "f2_service", schemas.FaultFamily.F5: "f5_channel"}


class FaultRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    family: schemas.FaultFamily
    target: str | None = None  # F2: domestic service id (e.g. DS-MSG-A); F5: channel (app/ussd/web/dealer)
    seed: int | None = None  # default: settings.seed


def _demo_only() -> None:
    if os.environ.get("AEGIS_DEMO") != "1":
        raise HTTPException(404, "پیدا نشد")


def _dirs() -> tuple[Path, Path]:
    gen = service.DATA_ROOT / "generated"
    return gen / "faults", gen / "faults_hidden"


def _generator():
    try:
        from sim import generate
    except ImportError:  # the api container mounts the repo's sim/ next to api/
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        from sim import generate
    return generate


def _next_id(hidden: Path) -> str:
    nums = [int(p.stem[3:]) for p in hidden.glob("FX-*.json") if _ID.fullmatch(p.stem)]
    return f"FX-{max(nums, default=0) + 1:03d}"


@router.post("", response_model=schemas.FaultInjection, status_code=201)
def inject(req: FaultRequest) -> schemas.FaultInjection:
    _demo_only()
    gen = _generator()
    overrides = {}
    if req.target is not None:
        key = _TARGET_KEY.get(req.family)
        if key is None:
            raise HTTPException(422, f"خطای {req.family.value} هدف نمی‌گیرد")
        overrides[key] = req.target
    public, hidden = _dirs()
    with _LOCK:
        hidden.mkdir(parents=True, exist_ok=True)
        fault_id = _next_id(hidden)
        try:
            truth, _ = gen.generate_scenario(req.seed if req.seed is not None else settings.seed, req.family.value,
                                             public / fault_id, gen.load_templates(), overrides)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        truth["scenario_id"] = f"faults/{fault_id}"
        (hidden / f"{fault_id}.json").write_text(json.dumps(truth, ensure_ascii=False, default=gen._default, indent=1),
                                                 encoding="utf-8")
    target = ",".join(f"{k}={v}" for k, v in truth["target"].items())
    return schemas.FaultInjection(fault_id=fault_id, family=req.family, target=target, phase=truth["phase"], hidden=True)


@router.get("/{fault_id}/result", response_model=schemas.FaultResult)
def result(fault_id: str) -> schemas.FaultResult:
    if settings.mock:
        from app.main import _fixture

        return _fixture("fault_result")
    _demo_only()
    if not _ID.fullmatch(fault_id):
        raise HTTPException(422, "شناسه خطا باید به شکل FX-001 باشد")
    _, hidden = _dirs()
    path = hidden / f"{fault_id}.json"
    if not path.exists():
        raise HTTPException(404, f"{fault_id} پیدا نشد")
    truth = json.loads(path.read_text(encoding="utf-8"))
    return score(fault_id, truth)


def score(fault_id: str, truth: dict) -> schemas.FaultResult:
    """Compare the monitor's alerts on the fault's scenario with the hidden record."""
    dataset = truth["scenario_id"]
    current = service.current()
    if service.current_dataset() == dataset and current is not None:
        res = current
    else:
        res, _, _ = service.replay(dataset, store=False)
    start = datetime.fromisoformat(truth["fault_start"])
    # an alert counts if its anomaly began after the fault (1 h slack for ingestion delay); the clean
    # scenario of the same seed raises none, so any such alert was caused by the injected fault
    hits = [a for a in res.alerts if a.started_at >= start - timedelta(hours=1)]
    if not hits:
        return schemas.FaultResult(fault_id=fault_id, detected=False, where=None, correct_cause_rank=None, time_to_detect_s=None)
    first = min(a.detected_at for a in hits)
    return schemas.FaultResult(fault_id=fault_id, detected=True, where="monitor", correct_cause_rank=None,
                               time_to_detect_s=(first - start).total_seconds())
