"""GET /api/v1/evaluation: reads what bench/run.py and eval_agent.py wrote, invents nothing when they have not run."""

from __future__ import annotations

import json

from bench import run
from fastapi.testclient import TestClient

from app import evaluation
from app.main import app


def _bench_out(tmp_path):
    rows = [run.Row("bench", "S1", 42, None, None, false_alarms=0),
            run.Row("bench", "S2", 42, "F2", "monitor", detected_monitor=True, time_to_detect_s=1800,
                    time_from_first_effect_s=900, impact_irr_truth=100, impact_irr_alert=90, merged_signals="deterministic")]
    probes = {"rehearsal (WS1)": 404}
    run.write_outputs(rows, run.aggregate(rows, probes), probes,
                      {"ran_at": "2026-12-03 10:00 UTC", "git": "abc1234", "generator_version": "g1", "embedder": "e", "api": "in-process"},
                      tmp_path)


def test_nothing_run_yet_means_no_numbers(tmp_path):
    rep = evaluation.build_report(tmp_path, [tmp_path])
    assert rep.bench is None and rep.agents == [] and rep.sources == []


def test_bench_metrics_round_trip(tmp_path):
    _bench_out(tmp_path)
    rep = evaluation.build_report(tmp_path, [tmp_path])
    assert rep.bench is not None and rep.bench.git == "abc1234"
    by = {m.name: m for m in rep.bench.metrics}
    assert by["تأخیر کشف پس از عرضه"].value.startswith("میانه 0.5 ساعت")  # bench's own string, unchanged
    assert by["کشف پیش از عرضه"].status == "اندازه‌گیری نشد"
    assert [f.family for f in rep.bench.families] == ["F2"] and rep.bench.families[0].impact_ratio == "0.900"
    assert rep.bench.blind == []


def _rec(family, rank, valid=None, lat=10.0, cost=1000, dropped=0):
    return {"scenario": family, "family": family, "alert_id": "A", "alert_title": "t", "model": "m", "correct_rank": rank,
            "hypotheses": [], "tool_calls": 3, "dropped_unsupported_claims": dropped, "cost_irr": cost, "latency_s": lat,
            "test_valid": valid}


def test_agent_summary_best_alert_per_family(tmp_path):
    recs = [_rec("F1", None), _rec("F1", 2, valid=True, lat=20.0), _rec("F2", 1, valid=False, dropped=1), _rec("F3", None, cost=None)]
    (tmp_path / "eval_agent.json").write_text(json.dumps({"meta": {"model": "qwen", "at": "t", "git": "g"}, "records": recs}), encoding="utf-8")
    rep = evaluation.build_report(tmp_path, [tmp_path])
    (a,) = rep.agents
    assert (a.role, a.alerts, a.families, a.top1_families, a.top3_families) == ("main", 4, 3, 1, 2)
    assert (a.tests_tried, a.tests_valid, a.dropped_unsupported_claims) == (2, 1, 1)
    assert a.median_latency_s == 10.0 and a.median_cost_irr is None  # one unknown price → no cost figure


def test_route_reads_eval_dir(tmp_path, monkeypatch):
    _bench_out(tmp_path)
    monkeypatch.setenv("AEGIS_EVAL_DIR", str(tmp_path))
    r = TestClient(app).get("/api/v1/evaluation")
    assert r.status_code == 200 and r.json()["bench"]["git"] == "abc1234"
