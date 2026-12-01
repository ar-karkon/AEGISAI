"""Offline checks for scripts/probe_arvan.py (no network, fake client)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace as NS

_spec = importlib.util.spec_from_file_location("probe_arvan", Path(__file__).resolve().parents[1] / "scripts" / "probe_arvan.py")
probe = importlib.util.module_from_spec(_spec)
sys.modules["probe_arvan"] = probe  # dataclasses look the module up by name
_spec.loader.exec_module(probe)

RULE = {
    "rule_id": "R-PRICE-48G",
    "description": "قیمت بسته ۴۸ گیگ شش‌ماهه باید ۱٬۱۵۰٬۰۰۰ ریال باشد",
    "field": "item.price_irr",
    "op": "eq",
    "value": 1_150_000,
    "clause_no": "3",
    "ambiguous_terms": [],
}


class FakeClient:
    def __init__(self, message=None, error=None):
        self._message, self._error = message, error
        self.chat = NS(completions=NS(create=self._create))

    def _create(self, **kwargs):
        if self._error:
            raise self._error
        return NS(choices=[NS(message=self._message)], usage=NS(prompt_tokens=10, completion_tokens=5))


def test_json_schema_valid_with_think_block():
    content = "<think>…</think>\n" + json.dumps(RULE, ensure_ascii=False)
    r = probe.probe_json_schema(FakeClient(NS(content=content, tool_calls=None)), "m")
    assert r.ok and r.tokens_in == 10 and "has<think>" in r.note


def test_json_schema_rejected_by_gateway_is_reported_not_raised():
    r = probe.probe_json_schema(FakeClient(error=ValueError("response_format unsupported")), "m")
    assert not r.ok and "ValueError" in r.note


def test_tool_calling_detected():
    call = NS(function=NS(name="get_alert", arguments='{"alert_id": "ALR-0142"}'))
    r = probe.probe_tools(FakeClient(NS(content=None, tool_calls=[call])), "m")
    assert r.ok


def test_tool_calling_absent():
    r = probe.probe_tools(FakeClient(NS(content="باشه", tool_calls=None)), "m")
    assert not r.ok and "no tool_calls" in r.note


def test_persian_rule_checks_value_and_language():
    r = probe.probe_persian_rule(FakeClient(NS(content="```json\n" + json.dumps(RULE, ensure_ascii=False) + "\n```", tool_calls=None)), "m")
    assert r.ok
    wrong = dict(RULE, value=115_000)
    r = probe.probe_persian_rule(FakeClient(NS(content=json.dumps(wrong), tool_calls=None)), "m")
    assert not r.ok


def test_embed_probe_checks_paraphrase_is_closer():
    class E:
        def __init__(self, vecs):
            self.embeddings = NS(create=lambda **kw: NS(data=[NS(index=i, embedding=v) for i, v in enumerate(vecs)],
                                                        usage=NS(prompt_tokens=30)))

    assert probe.probe_embed(E([[1, 0], [0.9, 0.1], [0, 1]]), "bge-m3").ok
    assert not probe.probe_embed(E([[1, 0], [0, 1], [0.9, 0.1]]), "bge-m3").ok
