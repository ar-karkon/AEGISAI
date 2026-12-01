"""Two-minute probe of the Arvan AI gateway (WS2, day 1).

Checks three capabilities of MODEL_MAIN (or --model) that the design depends on:
  A. response_format = json_schema  (structured output)
  B. native tool calling            (tools=[...])
  C. one Persian rule from a sample clause, validated with Pydantic
  D. BGE-M3 embeddings (dimension; a paraphrase must be closer than an unrelated sentence)
If A/C show `has<think>`, set LLM_NO_THINK=1 in .env and run again to compare latency and tokens.

Prints one line per check: ok, latency, tokens, and a short reason. It never prints the
API key and never dumps raw model output (only lengths, flags and a validated rule id),
so the output can be pasted into docs/DECISIONS.md.

Usage (from api/):  python scripts/probe_arvan.py [--model qwen3-30b-a3b] [--env ../.env]
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parents[2]

SAMPLE_CLAUSE = {
    "document_id": "CIRC-1405-07",
    "no": "3",
    "text": "قیمت بسته ۴۸ گیگابایت شش‌ماهه ۱٬۱۵۰٬۰۰۰ ریال تعیین می‌شود.",
}


class ProbeRule(BaseModel):
    """Small stand-in for schemas.Rule, kept flat so any JSON-schema dialect accepts it."""

    rule_id: str = Field(pattern=r"^R-[A-Z0-9-]+$")
    description: str
    field: str
    op: str = Field(pattern=r"^(eq|neq|lt|lte|gt|gte)$")
    value: int
    clause_no: str
    ambiguous_terms: list[str]


@dataclass
class Result:
    name: str
    ok: bool
    latency_ms: int
    tokens_in: int = 0
    tokens_out: int = 0
    note: str = ""


def load_env(path: Path) -> None:
    """Minimal .env reader; existing environment variables win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def _usage(resp) -> tuple[int, int]:
    u = getattr(resp, "usage", None)
    return (getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0)


def _flags(content: str | None) -> str:
    content = content or ""
    flags = [f"len={len(content)}"]
    if "<think>" in content:
        flags.append("has<think>")
    if any("؀" <= ch <= "ۿ" for ch in content):
        flags.append("persian")
    return " ".join(flags)


def _strip_think(content: str) -> str:
    if "</think>" in content:
        content = content.split("</think>", 1)[1]
    content = content.strip()
    if content.startswith("```"):
        content = content.strip("`")
        content = content.split("\n", 1)[1] if "\n" in content else content
    return content.strip()


def _err(e: Exception) -> str:
    status = getattr(e, "status_code", None)
    msg = str(e).replace("\n", " ")[:160]
    return f"{type(e).__name__}{f' {status}' if status else ''}: {msg}"


def rule_messages(json_hint: bool) -> list[dict]:
    system = (
        "تو قواعد قابل‌آزمون را از بند بخشنامه استخراج می‌کنی. فقط JSON برگردان. "
        "description فارسی و یک‌خطی باشد. مبلغ به ریال و عدد صحیح."
    )
    if json_hint:
        system += " قالب: " + json.dumps(ProbeRule.model_json_schema(), ensure_ascii=False)
    user = f"سند {SAMPLE_CLAUSE['document_id']}، بند {SAMPLE_CLAUSE['no']}:\n<clause>{SAMPLE_CLAUSE['text']}</clause>"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def probe_json_schema(client, model: str) -> Result:
    t0 = time.perf_counter()
    try:
        resp = client.chat.completions.create(
            model=model,
            temperature=0,
            messages=rule_messages(json_hint=False),
            response_format={
                "type": "json_schema",
                "json_schema": {"name": "rule", "strict": True, "schema": ProbeRule.model_json_schema()},
            },
        )
    except Exception as e:  # noqa: BLE001 — a probe reports, it does not crash
        return Result("A json_schema", False, int((time.perf_counter() - t0) * 1000), note=_err(e))
    ms = int((time.perf_counter() - t0) * 1000)
    content = resp.choices[0].message.content
    tin, tout = _usage(resp)
    try:
        ProbeRule.model_validate_json(_strip_think(content or ""))
        return Result("A json_schema", True, ms, tin, tout, _flags(content) + " valid")
    except ValidationError as e:
        return Result("A json_schema", False, ms, tin, tout, _flags(content) + f" invalid({e.error_count()} errors)")


def probe_tools(client, model: str) -> Result:
    tools = [
        {
            "type": "function",
            "function": {
                "name": "get_alert",
                "description": "جزئیات یک هشدار پایش را برمی‌گرداند",
                "parameters": {
                    "type": "object",
                    "properties": {"alert_id": {"type": "string"}},
                    "required": ["alert_id"],
                },
            },
        }
    ]
    messages = [
        {"role": "system", "content": "تو ایجنت تحقیق هستی. برای دیدن هشدار از ابزار استفاده کن."},
        {"role": "user", "content": "هشدار ALR-0142 را بررسی کن."},
    ]
    t0 = time.perf_counter()
    try:
        resp = client.chat.completions.create(model=model, temperature=0, messages=messages, tools=tools, tool_choice="auto")
    except Exception as e:  # noqa: BLE001
        return Result("B tool_calling", False, int((time.perf_counter() - t0) * 1000), note=_err(e))
    ms = int((time.perf_counter() - t0) * 1000)
    msg = resp.choices[0].message
    tin, tout = _usage(resp)
    calls = msg.tool_calls or []
    if not calls:
        return Result("B tool_calling", False, ms, tin, tout, "no tool_calls; " + _flags(msg.content))
    call = calls[0]
    try:
        args = json.loads(call.function.arguments or "{}")
    except json.JSONDecodeError:
        return Result("B tool_calling", False, ms, tin, tout, f"tool_call {call.function.name} with non-JSON args")
    ok = call.function.name == "get_alert" and args.get("alert_id") == "ALR-0142"
    return Result("B tool_calling", ok, ms, tin, tout, f"called {call.function.name} args_ok={ok}")


def probe_persian_rule(client, model: str) -> Result:
    """Prompt-only path (no response_format): the fallback complete_json uses if A fails."""
    t0 = time.perf_counter()
    try:
        resp = client.chat.completions.create(model=model, temperature=0, messages=rule_messages(json_hint=True))
    except Exception as e:  # noqa: BLE001
        return Result("C persian_rule", False, int((time.perf_counter() - t0) * 1000), note=_err(e))
    ms = int((time.perf_counter() - t0) * 1000)
    content = resp.choices[0].message.content
    tin, tout = _usage(resp)
    try:
        rule = ProbeRule.model_validate_json(_strip_think(content or ""))
    except ValidationError as e:
        return Result("C persian_rule", False, ms, tin, tout, _flags(content) + f" invalid({e.error_count()} errors)")
    persian = any("؀" <= ch <= "ۿ" for ch in rule.description)
    correct = rule.value == 1_150_000 and rule.clause_no in ("3", "۳")
    note = f"{_flags(content)} rule_id={rule.rule_id} persian_desc={persian} value_ok={rule.value == 1_150_000}"
    return Result("C persian_rule", persian and correct, ms, tin, tout, note)


def probe_embed(client, model: str) -> Result:
    texts = ["ترافیک پیام‌رسان داخلی از حجم بین‌الملل کم شد", "ترافیک پیامرسان داخلی با تعرفه خارجی حساب شد", "قیمت بسته ارزان است"]
    t0 = time.perf_counter()
    try:
        resp = client.embeddings.create(model=model, input=texts)
    except Exception as e:  # noqa: BLE001
        return Result("D embed", False, int((time.perf_counter() - t0) * 1000), note=_err(e))
    ms = int((time.perf_counter() - t0) * 1000)
    vecs = [d.embedding for d in sorted(resp.data, key=lambda d: d.index)]
    u = getattr(resp, "usage", None)
    tin = getattr(u, "prompt_tokens", 0) or getattr(u, "total_tokens", 0) or 0

    def cos(a, b):
        return sum(x * y for x, y in zip(a, b, strict=True)) / ((sum(x * x for x in a) ** 0.5) * (sum(y * y for y in b) ** 0.5))

    same, other = cos(vecs[0], vecs[1]), cos(vecs[0], vecs[2])
    ok = len(vecs) == 3 and same > other
    return Result("D embed", ok, ms, tin, 0, f"dim={len(vecs[0])} sim_paraphrase={same:.3f} sim_unrelated={other:.3f}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default=None, help="default: MODEL_MAIN")
    ap.add_argument("--env", default=str(ROOT / ".env"))
    args = ap.parse_args()

    load_env(Path(args.env))
    sys.path.insert(0, str(ROOT / "api"))
    from app import llm  # imported after .env so settings see the values
    from app.settings import settings

    model = args.model or settings.model_main
    try:
        client = llm.raw_client()
    except RuntimeError as e:
        print(f"cannot probe: {e}", file=sys.stderr)
        return 2

    print(f"model={model}  gateway={'set' if settings.arvan_base_url else 'missing'}")
    results = [probe_json_schema(client, model), probe_tools(client, model), probe_persian_rule(client, model),
               probe_embed(client, settings.model_embed)]
    print(f"{'check':<16} {'ok':<5} {'ms':>6} {'in':>6} {'out':>6}  note")
    for r in results:
        print(f"{r.name:<16} {r.ok!s:<5} {r.latency_ms:>6} {r.tokens_in:>6} {r.tokens_out:>6}  {r.note}")
    return 0 if all(r.ok for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
