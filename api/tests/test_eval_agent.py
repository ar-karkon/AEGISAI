"""scripts/eval_agent.py: scoring and report, with a scripted model on a generated F2 (no network)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from ws2_data import make_f2

from app.agent import AgentDecision
from app.llm import LLMResult
from app.memory import TestProposal

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
_spec = importlib.util.spec_from_file_location("eval_agent", SCRIPTS / "eval_agent.py")
ev = importlib.util.module_from_spec(_spec)
sys.modules["eval_agent"] = ev
_spec.loader.exec_module(ev)

F2 = {"family": "F2", "target": {"service_id": "DS-MSG-NEW"}}


@pytest.mark.parametrize("cause,ok", [
    ("سرویس داخلی جدید در فهرست تعرفه ترجیحی ثبت نشده", True),
    ("ترافیک DS-MSG-NEW با ضریب ۱/۱ حساب شد", True),
    ("خطای ضریب در یک کانال فروش", False),
    ("تأخیر در ثبت رخداد مصرف", False),  # "ثبت" alone is not enough: needs داخلی/ترجیحی too
])
def test_matches_f2(cause, ok):
    assert ev.matches(cause, F2) is ok


def test_matches_other_families():
    assert ev.matches("تخفیف خرید اول در تمدید زودهنگام دوباره اعمال شده", {"family": "F3", "target": {}})
    assert ev.matches("کسر تکراری برای یک پرداخت (callback دوباره)", {"family": "F4", "target": {}})
    assert ev.matches("تعرفه جدید در کانال سایت اعمال نشده", {"family": "F5", "target": {"channel": "web"}})
    assert not ev.matches("قیمت بسته درست است", {"family": "F1", "target": {"sku": "X-NEW"}})


def _result(v):
    return LLMResult(value=v, model="fake", tokens_in=100, tokens_out=20, cost_irr=None, latency_ms=1, calls=1, mode="json_schema")


def fake_complete(task, messages, schema):
    from app import llm

    llm._default._sink(actor="model:fake", action="llm.call", object_ref=task, detail={}, tokens_in=100, tokens_out=20,
                       cost_irr=3)  # what the real client audits; the meter sums it
    if schema is TestProposal:
        return _result(TestProposal.model_validate({
            "title": "هر سرویس داخلی مشمول با ضریب مصوب", "action": "usage", "service_id": "DS-MSG-NEW", "volume_mb": 63,
            "expect": {"and": [{"in": ["event.service_id", "registry.domestic"]}, {"eq": ["charge.rate", "tariff.domestic_rate"]}]}}))
    assert schema is AgentDecision
    seen = [m for m in messages if m["role"] == "user" and '"tool": "domestic_service_registry"' in m["content"]]
    if not seen:
        return _result(AgentDecision(thought_summary="t", action="tool", tool="domestic_service_registry", args={"service": "DS-MSG-NEW"}))
    ev_id = json.loads(seen[-1]["content"].split("\n")[1])["evidence_id"]
    return _result(AgentDecision(thought_summary="f", action="final", hypotheses=[
        {"cause": "خطای ضریب در یک کانال فروش", "missing": ["تفکیک کانال"]},
        {"cause": "سرویس داخلی جدید در فهرست تعرفه ترجیحی ثبت نشده", "supporting": [ev_id]},
    ]))


def test_evaluate_and_report_on_f2(tmp_path):
    root = make_f2(tmp_path)
    records = ev.evaluate(["F2"], root, complete=fake_complete)
    usage = [r for r in records if "داخلی" in r.alert_title or r.correct_rank]
    assert usage and usage[0].correct_rank == 1  # supported outranks insufficient
    r = usage[0]
    assert r.test_valid is True and r.test_attempts == 1 and r.tool_calls == 2
    assert r.tokens_in == 300 and r.cost_irr == 9 and r.errors == []  # 2 agent decisions + 1 test proposal
    md = ev.report(records, {"model": "fake", "at": "now", "git": "x"})
    assert "علت درست در رتبه ۱: 1/1" in md and "تست ساخته‌شده معتبر" in md


def test_refuses_without_gateway(monkeypatch, tmp_path):
    monkeypatch.delenv("ARVAN_BASE_URL", raising=False)
    monkeypatch.delenv("ARVAN_API_KEY", raising=False)
    assert ev.main(["--env", str(tmp_path / "none.env")]) == 2
