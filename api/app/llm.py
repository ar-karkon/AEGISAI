"""Single client for Arvan AI gateway (OpenAI-compatible). Owner: WS2.

Contract for every caller (extraction, agent, incident-to-test):
    complete_json(task: str, messages: list[dict], schema: type[BaseModel]) -> BaseModel
- temperature 0, timeout settings.llm_timeout_s, settings.llm_retries retries with backoff
- if the gateway rejects response_format=json_schema: prompt + Pydantic validation + one repair call
- every call writes an AuditEvent(action="llm.call") with tokens and cost in rials
- the model name comes from settings, never from the caller's code
Implementation: docs/PLAN.md «فراخوانی مدل».

Also: embed(texts) -> list[list[float]] (BGE-M3), used by WS4 for complaint clusters.
Callers that need tokens/latency (the agent's AgentStep) use complete_json_with_usage.

This is the only module in the repo that imports `openai`. Tests inject a fake client with
set_client() and capture audit records with set_audit_sink(); nothing here needs a network.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, ValidationError

from .schemas import AuditEvent
from .settings import settings

log = logging.getLogger("aegis.llm")

Role = Literal["main", "compare"]

# Prices in TOMAN per one million tokens (docs/PLAN.md «مدل‌های انتخابی», Arvan, 1405-09-08).
# Cost is reported in RIALS (1 toman = 10 rials), integer, rounded half up.
PRICES_TOMAN_PER_M: dict[str, tuple[int, int]] = {
    "qwen3-30b-a3b": (122_499, 367_501),
    "gpt-oss-120b": (48_000, 192_000),
    "bge-m3": (4_202, 0),
}

EMBED_BATCH = 64
# An embedding answer takes ~1 s; a request the gateway leaves hanging is cut after this and retried, instead of
# waiting the chat timeout (LLM_TIMEOUT_S, sized for long model answers). 0 = use LLM_TIMEOUT_S.
EMBED_TIMEOUT_S = float(os.environ.get("EMBED_TIMEOUT_S", "20"))


class EmbedCache:
    """Optional on-disk cache of embeddings, keyed by sha256(model, text). Off unless AEGIS_EMBED_CACHE names a file.

    A replay embeds the same few thousand demo tickets every time; with the cache only the first replay calls the
    gateway. The vector is the model's own answer, stored as is: same text + same model = same vector.
    """

    def __init__(self, path: str) -> None:
        import sqlite3

        self._db = sqlite3.connect(path, timeout=30, check_same_thread=False, isolation_level=None)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("CREATE TABLE IF NOT EXISTS emb (k TEXT PRIMARY KEY, v TEXT NOT NULL)")

    @staticmethod
    def key(model: str, text: str) -> str:
        return hashlib.sha256(f"{model}\x00{text}".encode()).hexdigest()

    def get_many(self, keys: list[str]) -> dict[str, list[float]]:
        out: dict[str, list[float]] = {}
        for i in range(0, len(keys), 500):
            chunk = keys[i : i + 500]
            rows = self._db.execute(f"SELECT k, v FROM emb WHERE k IN ({','.join('?' * len(chunk))})", chunk).fetchall()
            out.update({k: json.loads(v) for k, v in rows})
        return out

    def put_many(self, items: dict[str, list[float]]) -> None:
        self._db.executemany("INSERT OR REPLACE INTO emb (k, v) VALUES (?, ?)", [(k, json.dumps(v)) for k, v in items.items()])


_embed_cache: EmbedCache | None = None
_embed_cache_path: str | None = None


def _cache() -> EmbedCache | None:
    global _embed_cache, _embed_cache_path
    path = os.environ.get("AEGIS_EMBED_CACHE", "").strip()
    if not path:
        return None
    if _embed_cache is None or _embed_cache_path != path:
        try:
            _embed_cache, _embed_cache_path = EmbedCache(path), path
        except Exception as e:  # noqa: BLE001 - a broken cache must not stop embedding
            log.warning("embed cache %s unavailable: %s", path, e)
            return None
    return _embed_cache
_BACKOFF_BASE_S = 0.5
_TRANSIENT_NAMES = {"APITimeoutError", "APIConnectionError", "Timeout", "TimeoutError", "ConnectionError"}


class LLMError(RuntimeError):
    """The model did not return a valid answer after retries and the repair call."""


def cost_irr(model: str, tokens_in: int, tokens_out: int) -> int | None:
    """Cost of one call in rials, or None when the model has no known price (never guessed)."""
    price = PRICES_TOMAN_PER_M.get(model.lower())
    if price is None:
        return None
    micro_rials = (tokens_in * price[0] + tokens_out * price[1]) * 10
    return (micro_rials + 500_000) // 1_000_000


# ---------------------------------------------------------------- audit

AuditSink = Callable[..., Any]


class _MemoryAudit:
    """Fallback until WS3's audit.write() exists: hash-chained AuditEvents in memory (last 1000)."""

    def __init__(self) -> None:
        self.events: deque[AuditEvent] = deque(maxlen=1000)
        self._prev = "0" * 64

    def __call__(self, *, actor: str, action: str, object_ref: str, detail: dict, tokens_in: int, tokens_out: int, cost_irr: int) -> AuditEvent:
        at = datetime.now(UTC)
        body = json.dumps(
            [at.isoformat(), actor, action, object_ref, detail, tokens_in, tokens_out, cost_irr, self._prev],
            ensure_ascii=False,
            sort_keys=True,
            default=str,
        )
        digest = hashlib.sha256(body.encode()).hexdigest()
        ev = AuditEvent(
            at=at, actor=actor, action=action, object_ref=object_ref, detail=detail,
            tokens_in=tokens_in, tokens_out=tokens_out, cost_irr=cost_irr, prev_hash=self._prev, hash=digest,
        )
        self._prev = digest
        self.events.append(ev)
        return ev


memory_audit = _MemoryAudit()


_warned: list[bool] = []


def _db_audit(**kw: Any) -> Any:
    """WS3's hash-chained audit table; falls back to memory when there is no database (dev, tests)."""
    try:
        from . import audit

        return audit.write(**kw)
    except Exception as e:  # noqa: BLE001 - no DB must not lose the record
        if not _warned:
            log.warning("audit.write unavailable (%s); keeping audit records in memory", type(e).__name__)
            _warned.append(True)
        return memory_audit(**kw)


def _default_sink() -> AuditSink:
    return _db_audit


# ---------------------------------------------------------------- client


def raw_client(timeout_s: float | None = None) -> Any:
    """The bare OpenAI-compatible client for the Arvan gateway.

    Only for diagnostics (scripts/probe_arvan.py) and as the default transport of LLM.
    Retries are ours (LLM._with_retries), so the SDK's own retries are off.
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


@dataclass
class LLMResult[T: BaseModel]:
    value: T
    model: str
    tokens_in: int
    tokens_out: int
    cost_irr: int | None
    latency_ms: int
    calls: int  # HTTP calls made, including retries and the repair call
    mode: Literal["json_schema", "prompt"]
    repaired: bool = False


@dataclass
class _Usage:
    tokens_in: int = 0
    tokens_out: int = 0
    calls: int = 0
    errors: list[str] = field(default_factory=list)

    def add(self, resp: Any) -> None:
        u = getattr(resp, "usage", None)
        self.tokens_in += getattr(u, "prompt_tokens", 0) or 0
        self.tokens_out += getattr(u, "completion_tokens", 0) or 0


def _status(e: Exception) -> int | None:
    s = getattr(e, "status_code", None)
    return s if isinstance(s, int) else None


def _is_transient(e: Exception) -> bool:
    s = _status(e)
    if s is not None:
        return s in (408, 409, 429) or s >= 500
    return type(e).__name__ in _TRANSIENT_NAMES or isinstance(e, TimeoutError | ConnectionError)


def _rejects_json_schema(e: Exception) -> bool:
    """Gateway/model refused response_format=json_schema (vs. a real bad request)."""
    s = _status(e)
    text = str(e).lower()
    return s in (400, 404, 415, 422, 501) and any(k in text for k in ("response_format", "json_schema", "schema", "guided"))


def no_think() -> bool:
    """LLM_NO_THINK=1: ask Qwen3 to skip its <think> block (its documented "/no_think" switch). Decided by the
    gateway probe (scripts/probe_arvan.py); off by default. Other models ignore the marker."""
    return os.environ.get("LLM_NO_THINK", "0") == "1"


def _with_no_think(messages: list[dict]) -> list[dict]:
    msgs = [dict(m) for m in messages]
    for m in reversed(msgs):
        if m.get("role") == "user":
            m["content"] = f"{m['content']}\n/no_think"
            break
    return msgs


_THINK = re.compile(r"<think>.*?</think>", re.DOTALL)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$")


def extract_json_text(content: str | None) -> str:
    """Strip Qwen3 <think> blocks and markdown fences; return the outermost JSON object text."""
    text = _THINK.sub("", content or "").strip()
    text = _FENCE.sub("", text).strip()
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def _schema_instruction(schema: type[BaseModel]) -> str:
    js = json.dumps(schema.model_json_schema(by_alias=True), ensure_ascii=False)
    return (
        "پاسخ را فقط و فقط به‌صورت یک شیء JSON معتبر مطابق این JSON Schema بده؛ "
        "بدون توضیح، بدون markdown، بدون متن اضافه.\n"
        f"JSON Schema:\n{js}"
    )


def _with_schema_instruction(messages: list[dict], schema: type[BaseModel]) -> list[dict]:
    instr = _schema_instruction(schema)
    msgs = [dict(m) for m in messages]
    if msgs and msgs[0].get("role") == "system":
        msgs[0]["content"] = f"{msgs[0]['content']}\n\n{instr}"
    else:
        msgs.insert(0, {"role": "system", "content": instr})
    return msgs


class LLM:
    """One gateway client. The module-level default instance backs complete_json/embed."""

    def __init__(self, client: Any | None = None, audit_sink: AuditSink | None = None, sleep: Callable[[float], None] = time.sleep):
        self._client = client
        self._sink = audit_sink
        self._sleep = sleep
        self._json_schema_ok: dict[str, bool] = {}  # per model, learned at runtime

    # -- plumbing
    @property
    def client(self) -> Any:
        if self._client is None:
            self._client = raw_client()
        return self._client

    def _audit(self, *, model: str, task: str, usage: _Usage, detail: dict) -> None:
        cost = cost_irr(model, usage.tokens_in, usage.tokens_out)
        detail = {**detail, "calls": usage.calls}
        if cost is None:
            detail["cost_unknown"] = True
        if usage.errors:
            detail["errors"] = usage.errors[-3:]
        sink = self._sink or _default_sink()
        try:
            sink(
                actor=f"model:{model}", action="llm.call", object_ref=task, detail=detail,
                tokens_in=usage.tokens_in, tokens_out=usage.tokens_out, cost_irr=cost or 0,
            )
        except Exception:  # audit failure must be visible but must not hide the model answer
            log.exception("audit write failed for llm.call %s", task)

    def _with_retries(self, fn: Callable[[], Any], usage: _Usage) -> Any:
        attempts = settings.llm_retries + 1
        for i in range(attempts):
            usage.calls += 1
            try:
                return fn()
            except Exception as e:
                usage.errors.append(f"{type(e).__name__}:{_status(e)}")
                if not _is_transient(e) or i == attempts - 1:
                    raise
                self._sleep(_BACKOFF_BASE_S * (2**i))
        raise AssertionError("unreachable")

    def _model(self, role: Role) -> str:
        return settings.model_main if role == "main" else settings.model_compare

    def _chat(self, model: str, messages: list[dict], usage: _Usage, response_format: dict | None) -> str:
        if no_think():
            messages = _with_no_think(messages)
        kwargs: dict[str, Any] = {"model": model, "messages": messages, "temperature": 0}
        if response_format is not None:
            kwargs["response_format"] = response_format
        resp = self._with_retries(lambda: self.client.chat.completions.create(**kwargs), usage)
        usage.add(resp)
        return resp.choices[0].message.content or ""

    # -- public API
    def complete_json_with_usage[T: BaseModel](self, task: str, messages: list[dict], schema: type[T], *, role: Role = "main") -> LLMResult[T]:
        model = self._model(role)
        usage = _Usage()
        t0 = time.perf_counter()
        mode: Literal["json_schema", "prompt"] = "json_schema" if self._json_schema_ok.get(model, True) else "prompt"
        repaired = False
        try:
            content: str | None = None
            if mode == "json_schema":
                rf = {"type": "json_schema", "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema(by_alias=True)}}
                try:
                    content = self._chat(model, messages, usage, rf)
                    self._json_schema_ok[model] = True
                except Exception as e:
                    if not _rejects_json_schema(e):
                        raise
                    log.warning("gateway rejected json_schema for %s; falling back to prompt mode", model)
                    self._json_schema_ok[model] = False
                    mode = "prompt"
            prompted = _with_schema_instruction(messages, schema)
            if content is None:
                content = self._chat(model, prompted, usage, None)
            try:
                value = schema.model_validate_json(extract_json_text(content))
            except ValidationError as err:
                repaired = True
                repair = prompted + [
                    {"role": "assistant", "content": content[:4000]},
                    {
                        "role": "user",
                        "content": "پاسخ قبلی با JSON Schema نمی‌خواند. خطاها:\n"
                        f"{err.errors(include_url=False, include_input=False)}\n"
                        "فقط JSON اصلاح‌شده را برگردان.",
                    },
                ]
                content = self._chat(model, repair, usage, None)
                try:
                    value = schema.model_validate_json(extract_json_text(content))
                except ValidationError as err2:
                    raise LLMError(f"{task}: invalid JSON after repair ({err2.error_count()} errors)") from err2
        except Exception as e:
            self._audit(model=model, task=task, usage=usage, detail={"schema": schema.__name__, "mode": mode, "ok": False, "error": type(e).__name__})
            if isinstance(e, LLMError):
                raise
            raise LLMError(f"{task}: {type(e).__name__}: {str(e)[:200]}") from e
        latency = int((time.perf_counter() - t0) * 1000)
        self._audit(
            model=model, task=task, usage=usage,
            detail={"schema": schema.__name__, "mode": mode, "ok": True, "repaired": repaired, "latency_ms": latency},
        )
        return LLMResult(
            value=value, model=model, tokens_in=usage.tokens_in, tokens_out=usage.tokens_out,
            cost_irr=cost_irr(model, usage.tokens_in, usage.tokens_out), latency_ms=latency,
            calls=usage.calls, mode=mode, repaired=repaired,
        )

    def complete_json[T: BaseModel](self, task: str, messages: list[dict], schema: type[T], *, role: Role = "main") -> T:
        return self.complete_json_with_usage(task, messages, schema, role=role).value

    def embed(self, texts: Sequence[str], *, task: str = "embed") -> list[list[float]]:
        texts = list(texts)
        if not texts:
            return []
        model = settings.model_embed
        cache = _cache()
        keys = [EmbedCache.key(model, t) for t in texts] if cache else []
        known = cache.get_many(list(dict.fromkeys(keys))) if cache else {}
        todo = [t for t, k in zip(texts, keys, strict=True) if k not in known] if cache else texts
        todo = list(dict.fromkeys(todo))  # the same ticket text is embedded once per call
        usage = _Usage()
        fresh: list[list[float]] = []
        client = self.client
        if EMBED_TIMEOUT_S > 0 and hasattr(client, "with_options"):
            client = client.with_options(timeout=EMBED_TIMEOUT_S)
        try:
            for i in range(0, len(todo), EMBED_BATCH):
                batch = todo[i : i + EMBED_BATCH]
                resp = self._with_retries(lambda b=batch: client.embeddings.create(model=model, input=b), usage)
                u = getattr(resp, "usage", None)
                usage.tokens_in += getattr(u, "prompt_tokens", 0) or getattr(u, "total_tokens", 0) or 0
                data = sorted(resp.data, key=lambda d: getattr(d, "index", 0))
                if len(data) != len(batch):
                    raise LLMError(f"embed: got {len(data)} vectors for {len(batch)} texts")
                fresh.extend([list(d.embedding) for d in data])
        except Exception as e:
            self._audit(model=model, task=task, usage=usage, detail={"kind": "embed", "texts": len(texts), "ok": False, "error": type(e).__name__})
            if isinstance(e, LLMError):
                raise
            raise LLMError(f"{task}: {type(e).__name__}: {str(e)[:200]}") from e
        by_text = dict(zip(todo, fresh, strict=True))
        if todo or not cache:  # a call fully answered from the cache is not a model call: no audit record
            self._audit(model=model, task=task, usage=usage,
                        detail={"kind": "embed", "texts": len(texts), "ok": True, **({"cached": len(texts) - len(todo)} if cache else {})})
        if not cache:
            return [by_text[t] for t in texts]
        if by_text:
            cache.put_many({EmbedCache.key(model, t): v for t, v in by_text.items()})
        return [known[k] if k in known else by_text[t] for t, k in zip(texts, keys, strict=True)]


_default = LLM()


def set_client(client: Any | None) -> None:
    """Swap the transport of the default instance (tests, offline demo)."""
    _default._client = client
    _default._json_schema_ok.clear()


def set_audit_sink(sink: AuditSink | None) -> None:
    _default._sink = sink


def write_audit(*, actor: str, action: str, object_ref: str, detail: dict | None = None) -> None:
    """Audit record without tokens (agent tool calls etc.) through the same sink as llm.call."""
    sink = _default._sink or _default_sink()
    try:
        sink(actor=actor, action=action, object_ref=object_ref, detail=detail or {}, tokens_in=0, tokens_out=0, cost_irr=0)
    except Exception:
        log.exception("audit write failed for %s %s", action, object_ref)


def complete_json_with_usage[T: BaseModel](task: str, messages: list[dict], schema: type[T], *, role: Role = "main") -> LLMResult[T]:
    return _default.complete_json_with_usage(task, messages, schema, role=role)


def complete_json[T: BaseModel](task: str, messages: list[dict], schema: type[T], *, role: Role = "main") -> T:
    return _default.complete_json(task, messages, schema, role=role)


def embed(texts: Sequence[str]) -> list[list[float]]:
    return _default.embed(texts)
