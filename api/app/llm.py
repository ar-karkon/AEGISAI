"""Single client for Arvan AI gateway (OpenAI-compatible). Owner: WS2.

Contract for every caller (extraction, agent, incident-to-test):
    complete_json(task: str, messages: list[dict], schema: type[BaseModel]) -> BaseModel
- temperature 0, timeout settings.llm_timeout_s, settings.llm_retries retries with backoff
- if the gateway rejects response_format=json_schema: prompt + Pydantic validation + one repair call
- every call writes an AuditEvent(action="llm.call") with tokens and cost in rials
- the model name comes from settings, never from the caller's code
Implementation: docs/PLAN.md «فراخوانی مدل».

This is the only module in the repo that imports `openai`.
"""

from __future__ import annotations

from typing import Any

from .settings import settings


def raw_client(timeout_s: float | None = None) -> Any:
    """The bare OpenAI-compatible client for the Arvan gateway.

    Only for diagnostics (scripts/probe_arvan.py). Product code calls complete_json/embed.
    """
    from openai import OpenAI

    if not settings.arvan_base_url or not settings.arvan_api_key:
        raise RuntimeError("ARVAN_BASE_URL / ARVAN_API_KEY not set (see .env.example)")
    return OpenAI(
        base_url=settings.arvan_base_url,
        api_key=settings.arvan_api_key,
        timeout=timeout_s if timeout_s is not None else settings.llm_timeout_s,
        max_retries=0,
    )
