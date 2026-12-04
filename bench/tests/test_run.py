"""bench/run.py: scoring, aggregation and report — with a fake API so the test is fast."""

from bench import run
from fastapi.testclient import TestClient

from app.main import app

START = "2026-11-14T16:00:00+00:00"


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeClient:
    def __init__(self, alerts):
        self.alerts = alerts

    def post(self, path, json=None):
        return FakeResponse(200, {"state": "done"})

    def get(self, path):
        return FakeResponse(200, self.alerts)


def _alert(started, detected, impact=1000, kinds=("deterministic",)):
    return {"started_at": started, "detected_at": detected, "impact_irr": impact, "affected_events": 3,
            "signals": [{"kind": k} for k in kinds]}


def test_scores_fault_scenario():
    truth = {"seed": 42, "family": "F2", "fault_start": START, "first_affected_at": "2026-11-14T17:00:00+00:00",
             "impact_irr": 1000, "affected_events": 3, "expected_where": "monitor"}
    early = _alert("2026-11-10T00:00:00+00:00", "2026-11-10T01:00:00+00:00")  # before the fault: a false alarm
    hit = _alert("2026-11-14T17:00:00+00:00", "2026-11-14T18:30:00+00:00", kinds=("deterministic", "complaints"))
    row = run.run_scenario(FakeClient([early, hit]), "bench", "bench/S01", truth)
    assert row.detected_monitor and row.false_alarms == 1
    assert row.time_to_detect_s == 2.5 * 3600 and row.time_from_first_effect_s == 1.5 * 3600
    assert row.impact_irr_alert == row.impact_irr_truth == 1000
    assert row.merged_signals == "complaints+deterministic"


def test_clean_scenario_counts_every_alert_as_false():
    row = run.run_scenario(FakeClient([_alert(START, START)]), "bench", "bench/S02", {"family": None, "seed": 42})
    assert row.false_alarms == 1 and row.detected_monitor is None


def test_aggregate_reports_misses_and_unmeasured():
    rows = [run.Row("bench", "S1", 42, None, None, false_alarms=0),
            run.Row("bench", "S2", 42, "F2", "monitor", detected_monitor=True, time_to_detect_s=7200),
            run.Row("bench", "S3", 42, "F5", "monitor", detected_monitor=False)]
    probes = dict.fromkeys(["rehearsal (WS1)", "investigate (WS2)", "incident (WS2)", "propose-test (WS2)", "audit (WS3)"], 501)
    m = {x.name_fa: x for x in run.aggregate(rows, probes)}
    assert m["هشدار اشتباه"].status == "برآورده"
    lat = m["تأخیر کشف پس از عرضه"]
    assert lat.status == "زیر هدف" and "2.0 ساعت" in lat.value and "50% (1/2)" in lat.value
    assert m["کشف پیش از عرضه"].status == "اندازه‌گیری نشد" and m["کشف پیش از عرضه"].value == "—"
    assert m["علت درست در ۳ فرضیه اول"].value == "—"


def test_report_and_blind_privacy(tmp_path):
    rows = [run.Row("bench", "S2", 42, "F2", "monitor", detected_monitor=True, time_to_detect_s=3600),
            run.Row("blind", "blind/secret-name", 42, "F3", "monitor", detected_monitor=True, time_to_detect_s=600),
            run.Row("blind", "blind/clean-one", 43, None, None, false_alarms=2)]
    probes = {"rehearsal (WS1)": 404}
    run.write_outputs(rows, run.aggregate(rows, probes), probes,
                      {"ran_at": "x", "git": "x", "generator_version": "x", "embedder": "x", "api": "x"}, tmp_path)
    report = (tmp_path / "report.md").read_text(encoding="utf-8")
    assert "خطاهای کور: 1؛ کشف در پایش: 100% (1/1)" in report and "secret-name" not in report  # clean ones not in the denominator
    assert "سناریوی سالم کور: 1؛ هشدار اشتباه روی آن‌ها: 2" in report
    csv_text = (tmp_path / "results.csv").read_text(encoding="utf-8")
    assert csv_text.startswith("set,scenario_id") and "blind" not in csv_text  # results.csv can be committed
    assert "secret-name" in (tmp_path / "blind_results.csv").read_text(encoding="utf-8")
    metrics = (tmp_path / "metrics.json").read_text(encoding="utf-8")  # GET /api/v1/evaluation reads this file
    assert "secret-name" not in metrics and '"family": "F2"' in metrics


def test_probe_does_not_post():
    probes = run.probe(TestClient(app))
    assert probes["rehearsal (WS1)"] == 200 and probes["audit (WS3)"] != 501  # WS1 mounted POST /rehearsals; WS3 built /audit


def test_pre_launch_metric_from_rehearsals():
    rows = [run.Row("bench", f"S{i}", 42 + i, fam, "rehearsal", detected_rehearsal=hit)
            for i, (fam, hit) in enumerate([("F1", True), ("F4", True), ("F2", False), (None, False)])]
    m = {x.name_fa: x for x in run.aggregate(rows, {"rehearsal (WS1)": 200})}["کشف پیش از عرضه"]
    assert m.status == "برآورده" and m.value == "100% (2/2)"
    assert "F2: 0% (0/1)" in m.n and "توقف اشتباه روی normal: 0 از 1" in m.n
    assert "تست در هر پیش‌آزمون" not in m.n  # not measured → not printed
    rows[0].rehearsal_tests, rows[1].rehearsal_tests = 1200, 1250
    m = {x.name_fa: x for x in run.aggregate(rows, {"rehearsal (WS1)": 200})}["کشف پیش از عرضه"]
    assert "تست در هر پیش‌آزمون: 1200 تا 1250" in m.n
    rows[1].detected_rehearsal = False
    assert {x.name_fa: x for x in run.aggregate(rows, {"rehearsal (WS1)": 200})}["کشف پیش از عرضه"].status == "زیر هدف"


def test_rehearsal_through_the_api():
    row = run.Row("bench", "S1", 42, "F1", "rehearsal")
    run.rehearse(TestClient(app), row, "F1")
    assert row.rehearsal_status == 201 and row.detected_rehearsal is True
    assert row.rehearsal_tests and row.rehearsal_tests > 0  # measured from the report, never typed
    clean = run.Row("bench", "S0", 42, None, None)
    run.rehearse(TestClient(app), clean, None)
    assert clean.detected_rehearsal is False


def test_second_volume_regenerates_only_when_the_volume_differs(tmp_path, monkeypatch):
    """لا-۷: --subscribers N regenerates the bench data at that volume and restores the generator default after."""
    import json as _json

    from sim import generate

    bench = tmp_path / "generated" / "bench"
    (bench / "S01").mkdir(parents=True)
    (bench / "ground_truth.jsonl").write_text("{}\n", encoding="utf-8")
    (bench / "S01" / "manifest.json").write_text(_json.dumps({"subscribers": 2200}), encoding="utf-8")
    monkeypatch.setattr(run, "BENCH_DATA", bench)
    monkeypatch.setattr(run, "DATA", tmp_path)
    seen = []
    monkeypatch.setattr(generate, "generate_bench", lambda out, tpl: seen.append(generate.P["subscribers"]))
    default = generate.P["subscribers"]
    run.ensure_bench_data(False, 2200)
    assert seen == []  # same volume on disk: nothing regenerated
    run.ensure_bench_data(False, 35200)
    assert seen == [35200] and generate.P["subscribers"] == default
    assert run.bench_subscribers() == 2200
