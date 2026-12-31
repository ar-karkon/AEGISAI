"""/api/v1/society — synthetic society.

/params, /runs   deterministic scenario (logit + Bass), model.py
/voices          eight illustrative reactions, never counted, voices.py
/panels          the AI society: model-played agents choose over several rounds, code counts, panel.py (phase A, raw)
/panels/{id}/launch, /memory   a human marks an offer as launched; the agents remember it in later panels, recall.py
"""

from __future__ import annotations

import re
from typing import Literal

from fastapi import APIRouter, HTTPException, Path, Query

from .. import llm
from ..llm import LLMError
from ..schemas import (
    SocietyLaunchRequest,
    SocietyMemory,
    SocietyPanelRequest,
    SocietyPanelRun,
    SocietyPanelSummary,
    SocietyParam,
    SocietyRun,
    SocietyRunRequest,
    SocietyVoices,
    SocietyVoicesRequest,
)
from . import panel_store
from .model import load_params, run
from .voices import voices

router = APIRouter(prefix="/api/v1/society", tags=["society"])


@router.get("/params", response_model=list[SocietyParam])
def get_params() -> list[SocietyParam]:
    return list(load_params())


@router.post("/runs", response_model=SocietyRun)
def post_run(req: SocietyRunRequest) -> SocietyRun:
    try:
        return run(req)
    except ValueError as e:
        raise HTTPException(422, f"برای این اپراتور بسته ماهانه‌ای در کاتالوگ عمومی نیست: {e}") from e


@router.post("/voices", response_model=SocietyVoices)
def post_voices(req: SocietyVoicesRequest) -> SocietyVoices:
    try:
        return voices(req)
    except (LLMError, RuntimeError) as e:  # gateway not configured or down: say so, never invent a reaction
        raise HTTPException(503, "درگاه مدل در دسترس نیست؛ واکنش ایجنت‌ها ساخته نشد. عددهای شبیه‌سازی به مدل وابسته نیستند.") from e


NO_GATEWAY = "درگاه مدل در دسترس نیست؛ جامعه هوش مصنوعی بدون مدل زبانی اجرا نمی‌شود و هیچ پاسخی ساخته نشد."


@router.post("/panels", response_model=SocietyPanelRun)
def post_panel(req: SocietyPanelRequest, wait: bool = False) -> SocietyPanelRun:
    """Start (or find) the panel for this exact request. Poll GET /panels/{id} until state is done or failed."""
    if len({v.offer.operator for v in req.variants}) != 1:
        raise HTTPException(422, "همه نسخه‌ها باید برای یک اپراتور باشند؛ روی همان ایجنت‌ها مقایسه می‌شوند.")
    if len({v.label for v in req.variants}) != len(req.variants):
        raise HTTPException(422, "نام نسخه‌ها باید با هم فرق کند.")
    try:
        return panel_store.start(req, wait=wait)
    except panel_store.GatewayMissing as e:
        raise HTTPException(503, NO_GATEWAY) from e


@router.get("/panels/{panel_id}", response_model=SocietyPanelRun)
def get_panel(panel_id: str = Path(pattern=r"^PNL-[0-9a-f]{12}$")) -> SocietyPanelRun:
    run = panel_store.read(panel_id)
    if run is None:
        raise HTTPException(404, "چنین اجرایی از جامعه هوش مصنوعی پیدا نشد.")
    return run


Operator = Literal["همراه اول", "ایرانسل", "رایتل"]
PANEL_ID = r"^PNL-[0-9a-f]{12}$"
_HUMAN = re.compile(r"^human:[\w.\-/]+$")


@router.get("/panels", response_model=list[SocietyPanelSummary])
def list_panels(limit: int = Query(default=10, ge=1, le=50)) -> list[SocietyPanelSummary]:
    """Finished panels, newest first (no agents). Read by the advisory card on the rehearsal page."""
    return panel_store.recent(limit)


@router.post("/panels/{panel_id}/launch", response_model=SocietyMemory)
def post_launch(body: SocietyLaunchRequest, panel_id: str = Path(pattern=PANEL_ID)) -> SocietyMemory:
    """A person records that one variant of a finished panel was really launched. Only then do the agents remember it."""
    try:
        out = panel_store.launch(panel_id, body.variant_label, body.actor)
    except LookupError as e:
        raise HTTPException(404, "چنین اجرایی از جامعه هوش مصنوعی پیدا نشد.") from e
    except panel_store.NotLaunchable as e:
        raise HTTPException(409, f"این نسخه را نمی‌شود عرضه‌شده ثبت کرد: {e}") from e
    llm.write_audit(actor=body.actor, action="society.launch", object_ref=f"{panel_id}/{body.variant_label}", detail={"launches": len(out.launches)})
    return out


@router.get("/memory", response_model=SocietyMemory)
def get_memory(seed: int = 42, operator: Operator = "همراه اول") -> SocietyMemory:
    return panel_store.memory(seed, operator)


@router.delete("/memory", response_model=SocietyMemory)
def delete_memory(actor: str, seed: int = 42, operator: Operator = "همراه اول") -> SocietyMemory:
    """Forget every launch of this society. A person's decision, written to the audit log."""
    if not _HUMAN.match(actor):
        raise HTTPException(403, "پاک‌کردن حافظه جامعه فقط با تأیید انسان انجام می‌شود (actor باید human:<نقش> باشد).")
    before = len(panel_store.memory(seed, operator).launches)
    out = panel_store.forget(seed, operator)
    llm.write_audit(actor=actor, action="society.memory.clear", object_ref=f"seed:{seed}/{operator}", detail={"forgotten": before})
    return out
