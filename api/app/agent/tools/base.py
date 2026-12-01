"""Tool framework: whitelisted Pydantic inputs, ≤50 rows out, an `ev_…` id per call and per row.

Every tool is a pure read function `fn(src, args) -> ToolOutput`. `run_tool` is the only way the
agent reaches one: unknown tool, invalid arguments or an exception inside the tool come back as an
error observation (data), never as an exception, and still count against the budget.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from ...schemas import Evidence
from .source import ScenarioSource

MAX_ROWS = 50


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, str_max_length=300)


@dataclass
class ToolOutput:
    rows: list[dict[str, Any]]
    summary: str  # Persian, one line, written by code from the rows (never by the model)
    total: int | None = None  # rows that matched before the 50-row cap


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str  # Persian, shown to the model
    input_model: type[ToolInput]
    fn: Callable[[ScenarioSource, Any], ToolOutput]


REGISTRY: dict[str, ToolSpec] = {}


def tool(name: str, description: str, input_model: type[ToolInput]):
    def deco(fn: Callable[[ScenarioSource, Any], ToolOutput]):
        if name in REGISTRY:
            raise ValueError(f"tool {name} registered twice")
        REGISTRY[name] = ToolSpec(name, description, input_model, fn)
        return fn

    return deco


@dataclass
class ToolCall:
    """Outcome of one tool call, as kept by the orchestrator."""

    tool: str
    args: dict[str, Any]
    ok: bool
    latency_ms: int
    evidence: Evidence | None = None
    rows: list[dict[str, Any]] = field(default_factory=list)
    error: str | None = None

    def call_text(self) -> str:
        parts = ", ".join(f"{k}={_short(v)}" for k, v in self.args.items())
        return f"{self.tool}({parts})"


def _short(v: Any) -> str:
    if isinstance(v, list):
        return f"[{len(v)}]"
    s = v.isoformat() if isinstance(v, datetime) else str(v)
    return s if len(s) <= 40 else s[:37] + "…"


class EvidenceCounter:
    def __init__(self) -> None:
        self.n = 0

    def next(self) -> str:
        self.n += 1
        return f"ev_{self.n}"


def run_tool(src: ScenarioSource, name: str, args: dict[str, Any] | None, ids: EvidenceCounter) -> ToolCall:
    t0 = time.perf_counter()
    args = dict(args or {})

    def done(**kw: Any) -> ToolCall:
        return ToolCall(tool=name, args=args, latency_ms=int((time.perf_counter() - t0) * 1000), **kw)

    spec = REGISTRY.get(name)
    if spec is None:
        return done(ok=False, error=f"ابزار ناشناخته: {name}. فقط ابزارهای فهرست‌شده (همه فقط‌خواندنی) وجود دارند.")
    try:
        parsed = spec.input_model.model_validate(args)
    except ValidationError as e:
        msgs = "; ".join(f"{'.'.join(map(str, er['loc']))}: {er['msg']}" for er in e.errors(include_url=False, include_input=False)[:5])
        return done(ok=False, error=f"ورودی نامعتبر برای {name}: {msgs}")
    try:
        out = spec.fn(src, parsed)
    except Exception as e:  # noqa: BLE001 - tool errors go back to the agent as data
        return done(ok=False, error=f"خطای ابزار {name}: {type(e).__name__}: {str(e)[:200]}")

    ev_id = ids.next()
    rows = [{"evidence_id": f"{ev_id}.{i + 1}", **r} for i, r in enumerate(out.rows[:MAX_ROWS])]
    total = out.total if out.total is not None else len(out.rows)
    evidence = Evidence(evidence_id=ev_id, tool=name, summary=out.summary, rows=len(rows))
    call = done(ok=True, evidence=evidence, rows=rows)
    call.args = parsed.model_dump(mode="json", by_alias=True, exclude_none=True)
    if total > len(rows):
        call.evidence = evidence.model_copy(update={"summary": f"{out.summary} (نمایش {len(rows)} از {total})"})
    return call
