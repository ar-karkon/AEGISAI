"""app/llm.py with a fake transport: no network, no key."""

from __future__ import annotations

import json
from types import SimpleNamespace as NS

import pytest
from pydantic import BaseModel

from app import llm
from app.llm import LLM, LLMError, cost_irr, extract_json_text


class Out(BaseModel):
    rule_id: str
    value: int


class FakeHTTPError(Exception):
    def __init__(self, status: int, msg: str = "") -> None:
        super().__init__(msg or f"status {status}")
        self.status_code = status


class FakeClient:
    """Plays back a script of chat replies (str) or exceptions; records every request."""

    def __init__(self, chat=(), embed=()):
        self.chat_script, self.embed_script = list(chat), list(embed)
        self.requests: list[dict] = []
        self.chat = NS(completions=NS(create=self._chat))
        self.embeddings = NS(create=self._embed)

    def _chat(self, **kw):
        self.requests.append(kw)
        item = self.chat_script.pop(0)
        if isinstance(item, Exception):
            raise item
        return NS(choices=[NS(message=NS(content=item))], usage=NS(prompt_tokens=1000, completion_tokens=200))

    def _embed(self, **kw):
        self.requests.append(kw)
        item = self.embed_script.pop(0) if self.embed_script else None
        if isinstance(item, Exception):
            raise item
        data = [NS(index=i, embedding=[float(i), 1.0]) for i in range(len(kw["input"]))][::-1]  # out of order on purpose
        return NS(data=data, usage=NS(prompt_tokens=7 * len(kw["input"])))


GOOD = json.dumps({"rule_id": "R-X", "value": 1_150_000})


def make(chat=(), embed=()):
    audit: list[dict] = []
    client = FakeClient(chat, embed)
    return LLM(client=client, audit_sink=lambda **kw: audit.append(kw), sleep=lambda s: None), client, audit


def test_cost_in_integer_rials_from_plan_prices():
    # qwen3: 122,499 / 367,501 toman per 1M → 1000 in + 200 out = 1224.99 + 735.002 rials
    assert cost_irr("qwen3-30b-a3b", 1000, 200) == 1960
    assert cost_irr("bge-m3", 1_000_000, 0) == 42_020
    assert cost_irr("unknown-model", 10, 10) is None


def test_json_schema_path_and_audit():
    m, client, audit = make([GOOD])
    res = m.complete_json_with_usage("extract:CIRC-1/3", [{"role": "user", "content": "x"}], Out)
    assert res.value == Out(rule_id="R-X", value=1_150_000)
    assert res.mode == "json_schema" and res.calls == 1 and not res.repaired
    req = client.requests[0]
    assert req["temperature"] == 0 and req["response_format"]["type"] == "json_schema"
    assert req["model"] == llm.settings.model_main
    (a,) = audit
    assert a["action"] == "llm.call" and a["object_ref"] == "extract:CIRC-1/3"
    assert a["tokens_in"] == 1000 and a["tokens_out"] == 200 and a["cost_irr"] == 1960
    assert a["actor"] == f"model:{llm.settings.model_main}"


def test_gateway_rejects_json_schema_falls_back_to_prompt_and_remembers():
    m, client, _ = make([FakeHTTPError(400, "response_format json_schema not supported"), GOOD, GOOD])
    res = m.complete_json_with_usage("t", [{"role": "system", "content": "sys"}, {"role": "user", "content": "x"}], Out)
    assert res.mode == "prompt" and res.value.value == 1_150_000
    fallback = client.requests[1]
    assert "response_format" not in fallback and "JSON Schema" in fallback["messages"][0]["content"]
    assert fallback["messages"][0]["content"].startswith("sys")
    m.complete_json("t", [{"role": "user", "content": "x"}], Out)  # second call goes straight to prompt mode
    assert "response_format" not in client.requests[2] and len(client.requests) == 3


def test_think_block_and_fences_are_stripped():
    assert extract_json_text("<think>hmm {no}</think>\n```json\n" + GOOD + "\n```") == GOOD
    m, _, _ = make(["<think>…</think>" + GOOD])
    assert m.complete_json("t", [], Out).rule_id == "R-X"


def test_one_repair_call_then_success():
    m, client, audit = make(['{"rule_id": "R-X"}', GOOD])
    res = m.complete_json_with_usage("t", [{"role": "user", "content": "x"}], Out)
    assert res.repaired and res.calls == 2
    assert "خطاها" in client.requests[1]["messages"][-1]["content"]
    assert audit[0]["detail"]["repaired"] is True


def test_invalid_after_repair_raises_and_is_audited():
    m, _, audit = make(["nope", "still nope"])
    with pytest.raises(LLMError):
        m.complete_json("t", [], Out)
    assert audit[0]["detail"]["ok"] is False and audit[0]["tokens_in"] == 2000


def test_transient_errors_retry_with_backoff_then_succeed():
    sleeps: list[float] = []
    client = FakeClient([FakeHTTPError(503), FakeHTTPError(429), GOOD])
    m = LLM(client=client, audit_sink=lambda **kw: None, sleep=sleeps.append)
    res = m.complete_json_with_usage("t", [], Out)
    assert res.calls == 3 and sleeps == [0.5, 1.0]


def test_retries_exhausted_raise_llm_error():
    m, _, audit = make([FakeHTTPError(503)] * (llm.settings.llm_retries + 1))
    with pytest.raises(LLMError):
        m.complete_json("t", [], Out)
    assert audit[0]["detail"]["calls"] == llm.settings.llm_retries + 1


def test_bad_request_is_not_retried():
    m, client, _ = make([FakeHTTPError(401, "bad key")])
    with pytest.raises(LLMError):
        m.complete_json("t", [], Out)
    assert len(client.requests) == 1


def test_embed_batches_keeps_order_and_audits():
    m, client, audit = make()
    texts = [f"t{i}" for i in range(llm.EMBED_BATCH + 3)]
    vecs = m.embed(texts)
    assert len(vecs) == len(texts) and vecs[0] == [0.0, 1.0] and vecs[llm.EMBED_BATCH] == [0.0, 1.0]
    assert len(client.requests) == 2 and client.requests[0]["model"] == llm.settings.model_embed
    assert audit[0]["tokens_in"] == 7 * len(texts) and audit[0]["detail"]["kind"] == "embed"
    assert m.embed([]) == []


def test_memory_audit_is_hash_chained():
    sink = llm._MemoryAudit()
    a = sink(actor="model:x", action="llm.call", object_ref="t", detail={}, tokens_in=1, tokens_out=1, cost_irr=0)
    b = sink(actor="model:x", action="llm.call", object_ref="t", detail={}, tokens_in=1, tokens_out=1, cost_irr=0)
    assert b.prev_hash == a.hash and a.hash != b.hash


def test_module_level_functions_use_injected_client():
    llm.set_client(FakeClient([GOOD]))
    captured: list[dict] = []
    llm.set_audit_sink(lambda **kw: captured.append(kw))
    try:
        assert llm.complete_json("t", [], Out).value == 1_150_000
        assert len(captured) == 1
    finally:
        llm.set_client(None)
        llm.set_audit_sink(None)


def test_only_llm_imports_openai():
    import pathlib
    import re

    app_dir = pathlib.Path(llm.__file__).parent
    offenders = [
        str(p.relative_to(app_dir))
        for p in app_dir.rglob("*.py")
        if p.name != "llm.py" and re.search(r"^\s*(import openai|from openai)", p.read_text(encoding="utf-8"), re.MULTILINE)
    ]
    assert offenders == []


def test_no_think_switch_marks_the_last_user_message(monkeypatch):
    m, client, _ = make([GOOD, GOOD])
    m.complete_json("t", [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], Out)
    assert "/no_think" not in json.dumps(client.requests[0]["messages"])
    monkeypatch.setenv("LLM_NO_THINK", "1")
    m.complete_json("t", [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}], Out)
    assert client.requests[1]["messages"][-1]["content"].endswith("/no_think")
    assert client.requests[1]["messages"][0]["content"] == "s"


def test_embed_cache_calls_the_gateway_once_per_text(tmp_path, monkeypatch):
    """AEGIS_EMBED_CACHE: a replay re-embeds the same demo tickets; only texts not seen before reach the gateway."""
    monkeypatch.setenv("AEGIS_EMBED_CACHE", str(tmp_path / "emb.sqlite3"))
    m, client, audit = make()
    first = m.embed(["a", "b", "a"])
    assert [r["input"] for r in client.requests] == [["a", "b"]]  # duplicates in one call are sent once
    assert first[0] == first[2]
    second = m.embed(["b", "c"])
    assert [r["input"] for r in client.requests] == [["a", "b"], ["c"]]
    assert second[0] == first[1]  # "b" came from the cache, the same vector the model gave the first time
    assert m.embed(["a", "c"]) == [first[0], second[1]] and len(client.requests) == 2
    assert len(audit) == 2  # an answer served only from the cache is not a model call


def test_embed_without_cache_is_unchanged(monkeypatch):
    monkeypatch.delenv("AEGIS_EMBED_CACHE", raising=False)
    m, client, _ = make()
    m.embed(["a"])
    m.embed(["a"])
    assert len(client.requests) == 2
