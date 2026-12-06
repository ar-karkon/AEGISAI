"""/api/v1/society — synthetic society prototype (scenario, not forecast). See model.py for the method."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from ..llm import LLMError
from ..schemas import SocietyParam, SocietyRun, SocietyRunRequest, SocietyVoices, SocietyVoicesRequest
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
