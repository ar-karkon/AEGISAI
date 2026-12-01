"""Runtime settings, read from environment (.env via compose). Never hard-code secrets."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "postgresql+psycopg://aegis:aegis@localhost:5432/aegis"))
    api_key: str = field(default_factory=lambda: _env("AEGIS_API_KEY"))
    mock: bool = field(default_factory=lambda: _env("AEGIS_MOCK", "0") == "1")
    arvan_base_url: str = field(default_factory=lambda: _env("ARVAN_BASE_URL"))
    arvan_api_key: str = field(default_factory=lambda: _env("ARVAN_API_KEY"))
    model_main: str = field(default_factory=lambda: _env("MODEL_MAIN", "qwen3-30b-a3b"))
    model_compare: str = field(default_factory=lambda: _env("MODEL_COMPARE", "gpt-oss-120b"))
    model_embed: str = field(default_factory=lambda: _env("MODEL_EMBED", "bge-m3"))
    llm_timeout_s: int = field(default_factory=lambda: int(_env("LLM_TIMEOUT_S", "60")))
    llm_retries: int = field(default_factory=lambda: int(_env("LLM_RETRIES", "2")))
    agent_tool_budget: int = field(default_factory=lambda: int(_env("AGENT_TOOL_BUDGET", "12")))
    agent_time_budget_s: int = field(default_factory=lambda: int(_env("AGENT_TIME_BUDGET_S", "300")))
    seed: int = field(default_factory=lambda: int(_env("AEGIS_SEED", "42")))


settings = Settings()
