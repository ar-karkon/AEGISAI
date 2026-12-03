"""ع-۲۱ and ع-۲۲: docs/RESULTS.md is generated from docs/results/, and every deck/video number has a source."""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "api" / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


results = _load("results")
check_numbers = _load("check_numbers")


def test_results_table_is_up_to_date():
    assert results.main(["--check"]) == 0, "run `make results`"


def test_unmeasured_rows_say_so_never_a_number(tmp_path, monkeypatch):
    monkeypatch.setattr(results, "SRC", tmp_path)  # no outputs at all
    table = results.table()
    assert table.count("اندازه‌گیری نشده") >= 15
    body = [line for line in table.splitlines() if line.startswith(("| ۵ ", "| ۷ "))]
    assert body and all("—" in line for line in body)


def test_agent_rows_come_from_eval_output(tmp_path, monkeypatch):
    shutil.copy(ROOT / "docs" / "results" / "bench_metrics.json", tmp_path / "bench_metrics.json")
    rec = {"scenario": "F2", "family": "F2", "alert_id": "ALR-1", "correct_rank": 1, "test_valid": True, "latency_s": 42.5,
           "cost_irr": 86000, "dropped_unsupported_claims": 0}
    (tmp_path / "eval_agent.json").write_text(
        '{"meta": {"model": "m", "at": "t", "git": "abc1234"}, "records": [' + __import__("json").dumps(rec) + "]}", encoding="utf-8")
    monkeypatch.setattr(results, "SRC", tmp_path)
    t = results.table()
    assert "| ۵ | ایجنت (m): علت درست در رتبه ۱ (top-1) | ۶۰٪ یا بیشتر | **۱ از ۱** خانواده خطا" in t
    assert "**۴۲٫۵ ثانیه**" in t and "**۸۶٬۰۰۰ ریال**" in t and "`abc1234`" in t


def test_fa_formatting():
    assert results.fa("میانه 25.9 ساعت؛ 93% (14/15)") == "میانه ۲۵٫۹ ساعت؛ ۹۳٪ (۱۴/۱۵)"
    assert results.fa("86,000 `F2` Qwen3") == "۸۶٬۰۰۰ `F2` Qwen3"


def test_deck_and_video_numbers_all_have_a_source():
    assert check_numbers.unsourced() == []


def test_an_invented_number_is_caught(tmp_path):
    for f in check_numbers.SOURCES + check_numbers.CHECKED:
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        if (ROOT / f).exists():
            shutil.copy(ROOT / f, tmp_path / f)
    deck = tmp_path / "docs" / "DECK_CONTENT.md"
    deck.write_text(deck.read_text(encoding="utf-8") + "\nکشف در **۹۸۷۶ ثانیه** و صرفه‌جویی 3,141,592 ریال\n", encoding="utf-8")
    found = check_numbers.unsourced(tmp_path)
    assert any("«۹۸۷۶»" in p for p in found) and any("«۳٬۱۴۱٬۵۹۲»" in p for p in found)


def test_names_times_and_meta_lines_are_not_numbers():
    assert check_numbers.tokens(check_numbers._clean("Qwen3 30B و gpt-oss-120b در ۰:۴۰ تا 4:20، F2 و `ev_12`")) == set()
