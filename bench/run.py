"""Benchmark (WS4) — `make bench`.

Runs every scenario (F1..F5 x 5 seeds + 5 clean scenarios, and the blind set in data/blind/ when it
exists) THROUGH THE HTTP API, the way a user would, then compares what AEGIS reported with the
ground truth that only this script reads. Output: bench/out/report.md, bench/out/results.csv and bench/out/metrics.json (for GET /api/v1/evaluation).

    python -m bench.run                       # in-process API (FastAPI TestClient)
    AEGIS_API_URL=https://… python -m bench.run   # a running deployment (X-API-Key from AEGIS_API_KEY)
    python -m bench.run --regen               # regenerate data/generated/bench first

Rules (bench/CLAUDE.md): no number is typed by hand. A metric whose endpoint is not built yet is
reported as «اندازه‌گیری نشد» with the HTTP status that proves it, never estimated. Numbers below
target are reported as they are.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BENCH_DATA = DATA / "generated" / "bench"
BLIND = DATA / "blind"
OUT = Path(__file__).resolve().parent / "out"
SLACK = timedelta(hours=1)  # an alert whose anomaly starts up to 1 h before the fault still counts (ingestion delay)
WINDOW_DAYS = 30


# ------------------------------------------------------------------ API client

def make_client():
    url = os.environ.get("AEGIS_API_URL")
    if url:
        import httpx

        return httpx.Client(base_url=url, headers={"X-API-Key": os.environ.get("AEGIS_API_KEY", "")}, timeout=600)
    sys.path.insert(0, str(ROOT / "api"))
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)


# ------------------------------------------------------------------ per-scenario result

@dataclass
class Row:
    set: str
    scenario_id: str
    seed: int | None
    family: str | None
    expected_where: str | None
    replay_status: int = 0
    alerts_total: int = 0
    false_alarms: int = 0
    detected_monitor: bool | None = None
    detected_rehearsal: bool | None = None  # buggy build «blocked» before launch; None = not measured
    rehearsal_status: int = 0  # HTTP status of POST /rehearsals (0 = not called)
    rehearsal_tests: int | None = None  # tests the rehearsal ran (sum of report counts); None = not measured
    time_to_detect_s: float | None = None
    time_from_first_effect_s: float | None = None
    impact_irr_truth: int | None = None
    impact_irr_alert: int | None = None
    affected_truth: int | None = None
    affected_alert: int | None = None
    merged_signals: str = ""
    cause_rank: int | None = None  # None = not measured


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


REHEARSAL_RULESET = "RS-07-DEMO"  # WS1's approved demo ruleset (make demo stores it)


def rehearse(client, row: Row, family: str | None) -> None:
    """Pre-launch rehearsal of the build this scenario runs: buggy with the scenario's fault, or normal when clean.

    The family only CONFIGURES the simulated system under test (which build is about to launch); the rehearsal
    itself never sees it. Blind faults have no switch in the simulator, so they are not measured here.
    detected_rehearsal = the build is «blocked»; on a clean scenario True is a false block.
    """
    body = {"ruleset_id": REHEARSAL_RULESET, "sut_version": "buggy" if family else "normal", "faults": [family] if family else None}
    r = client.post("/api/v1/rehearsals", json=body)
    row.rehearsal_status = r.status_code
    if r.status_code not in (200, 201):
        return
    rid = r.json().get("result_ref")
    rep = client.get(f"/api/v1/rehearsals/{rid}/report") if rid else None
    if rep is not None and rep.status_code == 200:
        row.detected_rehearsal = rep.json()["readiness"] == "blocked"
        row.rehearsal_tests = sum(rep.json().get("counts", {}).values()) or None


def run_scenario(client, set_name: str, dataset: str, truth: dict) -> Row:
    row = Row(set=set_name, scenario_id=dataset, seed=truth.get("seed"), family=truth.get("family"),
              expected_where=truth.get("expected_where"))
    if set_name == "bench":
        rehearse(client, row, row.family)
    r = client.post("/api/v1/replay", json={"dataset": dataset})
    row.replay_status = r.status_code
    if r.status_code != 200:
        return row
    alerts = client.get("/api/v1/alerts").json()
    row.alerts_total = len(alerts)
    start = _dt(truth.get("fault_start"))
    if start is None:  # clean scenario: every alert is a false alarm
        row.false_alarms = len(alerts)
        return row
    hits = [a for a in alerts if _dt(a["started_at"]) >= start - SLACK]
    row.false_alarms = len(alerts) - len(hits)
    row.detected_monitor = bool(hits)
    row.impact_irr_truth, row.affected_truth = truth.get("impact_irr"), truth.get("affected_events")
    if hits:
        first = min(hits, key=lambda a: a["detected_at"])
        row.time_to_detect_s = (_dt(first["detected_at"]) - start).total_seconds()
        effect = _dt(truth.get("first_affected_at"))
        if effect:
            row.time_from_first_effect_s = (_dt(first["detected_at"]) - effect).total_seconds()
        impacts = [a["impact_irr"] for a in hits if a["impact_irr"] is not None]
        row.impact_irr_alert = sum(impacts) if impacts else None
        row.affected_alert = sum(a["affected_events"] for a in hits)
        row.merged_signals = "+".join(sorted({s["kind"] for a in hits for s in a["signals"]}))
    return row


# ------------------------------------------------------------------ endpoint probes (modules owned by other WS)

def probe(client) -> dict[str, int]:
    """Is each endpoint a later metric needs built yet? 404/405/501 = not built.

    GET routes are called (safe). POST routes are NOT called — that would start real work — and are
    looked up in /openapi.json instead: present = 200, absent = 404. A present route may still be a 501 stub.
    """
    try:
        paths = client.get("/openapi.json").json().get("paths", {})
    except Exception:  # noqa: BLE001 - a probe never stops the bench
        paths = {}
    calls = {
        "rehearsal (WS1)": ("post", "/api/v1/rehearsals"),
        "investigate (WS2)": ("post", "/api/v1/alerts/{alert_id}/investigate"),
        "incident (WS2)": ("get", "/api/v1/incidents/probe"),
        "propose-test (WS2)": ("post", "/api/v1/incidents/{incident_id}/propose-test"),
        "audit (WS3)": ("get", "/api/v1/audit"),
    }
    out = {}
    for name, (method, path) in calls.items():
        if method == "post":
            out[name] = 200 if "post" in paths.get(path, {}) else 404
            continue
        try:
            out[name] = client.get(path).status_code
        except Exception:  # noqa: BLE001
            out[name] = -1
    return out


def built(status: int) -> bool:
    return status not in (-1, 404, 405, 501)


# ------------------------------------------------------------------ aggregation

@dataclass
class Metric:
    name_fa: str
    definition_fa: str
    target_fa: str
    value: str
    status: str  # «برآورده» | «زیر هدف» | «اندازه‌گیری نشد» | «گزارش»
    n: str = ""
    reference: str = "—"


def _pct(k: int, n: int) -> str:
    return f"{100 * k / n:.0f}% ({k}/{n})" if n else "—"


def _hours(s: float) -> str:
    return f"{s / 3600:.1f} ساعت"


def aggregate(rows: list[Row], probes: dict[str, int]) -> list[Metric]:
    bench = [r for r in rows if r.set == "bench"]
    faulty = [r for r in bench if r.family]
    clean = [r for r in bench if not r.family]
    m: list[Metric] = []

    pre = [r for r in faulty if r.family in ("F1", "F4")]
    st = probes.get("rehearsal (WS1)", -1)
    measured = [r for r in pre if r.detected_rehearsal is not None]
    if measured and built(st):
        k = sum(1 for r in measured if r.detected_rehearsal)
        others = {f: [r for r in faulty if r.family == f and r.detected_rehearsal is not None] for f in ("F2", "F3", "F5")}
        also = "، ".join(f"{f}: {_pct(sum(1 for r in rs if r.detected_rehearsal), len(rs))}" for f, rs in others.items() if rs)
        clean_runs = [r for r in clean if r.detected_rehearsal is not None]
        false_blocks = sum(1 for r in clean_runs if r.detected_rehearsal)
        note = f"{len(measured)} سناریو (پیش‌آزمون به seed وابسته نیست)؛ متوقف در خانواده‌های دیگر: {also or '—'}؛ " \
               f"توقف اشتباه روی normal: {false_blocks} از {len(clean_runs)}"
        sizes = [r.rehearsal_tests for r in bench if r.rehearsal_tests]
        if sizes:
            note += f"؛ تست در هر پیش‌آزمون: {min(sizes)}" + (f" تا {max(sizes)}" if max(sizes) != min(sizes) else "")
        m.append(Metric("کشف پیش از عرضه", "سهم سناریوهای F1 و F4 که نسخه buggy «متوقف» می‌شود", "۱۰۰٪",
                        _pct(k, len(measured)), "برآورده" if k == len(measured) == len(pre) else "زیر هدف", note))
    else:
        m.append(Metric("کشف پیش از عرضه", "سهم سناریوهای F1 و F4 که نسخه buggy «متوقف» می‌شود", "۱۰۰٪",
                        "—", "اندازه‌گیری نشد", f"{len(pre)} سناریو؛ POST /rehearsals → {st}"))

    alarms = sum(r.false_alarms for r in bench)
    days = len(clean) * WINDOW_DAYS
    per_day = alarms / days if days else None
    m.append(Metric("هشدار اشتباه", "هشدار روی نسخه normal (و هشدار پیش از شروع خطا در سناریوهای معیوب) در ۳۰ روز",
                    "کمتر از ۱ هشدار در روز", "—" if per_day is None else f"{per_day:.3f} در روز ({alarms} هشدار)",
                    "—" if per_day is None else ("برآورده" if per_day < 1 else "زیر هدف"), f"{len(clean)} سناریوی سالم × ۳۰ روز"))

    post = [r for r in faulty if r.family in ("F2", "F3", "F5")]
    lat = sorted(r.time_to_detect_s for r in post if r.time_to_detect_s is not None)
    if post:
        med = statistics.median(lat) if lat else None
        under = sum(1 for x in lat if x < 3600)
        val = (f"میانه {_hours(med)}؛ کشف {_pct(len(lat), len(post))}؛ زیر ۱ ساعت {_pct(under, len(post))}"
               if med is not None else f"هیچ کشفی ({len(post)} سناریو)")
        ok = med is not None and med < 3600 and len(lat) == len(post)
        m.append(Metric("تأخیر کشف پس از عرضه", "زمان شبیه‌سازی از شروع خطا تا هشدار (F2، F3، F5)", "کمتر از ۱ ساعت",
                        val, "برآورده" if ok else "زیر هدف", f"{len(post)} سناریو"))

    for name, definition, target, ref, key in [
        ("علت درست در ۳ فرضیه اول", "فرضیه مطابق ground truth در رتبه ۱ تا ۳", "۷۰٪ یا بیشتر", "RCACopilot مایکروسافت، ۰٫۷۶۶", "investigate (WS2)"),
        ("ادعای بدون شاهد", "ادعاهای پرونده که شناسه شاهد معتبر ندارند", "۰", "—", "incident (WS2)"),
        ("تست معتبر از حادثه", "تستی که روی buggy شکست و روی fixed موفق است، از کل حوادث", "۶۰٪ یا بیشتر", "LIBRO، ۳۳٪", "propose-test (WS2)"),
        ("پذیرش کارشناس", "تست‌هایی که کارشناس بدون ویرایش اساسی تأیید می‌کند", "۷۰٪ یا بیشتر", "Meta ACH، ۷۳٪", None),
        ("جلوگیری از تکرار", "کمپین دوم با همان خانواده خطا پیش از عرضه متوقف می‌شود", "۱۰۰٪ برای حوادث تأییدشده", "—", "propose-test (WS2)"),
        ("زمان و هزینه هر تحقیق", "میانه زمان و هزینه (ریال) هر اجرا از audit_events", "اندازه‌گیری و گزارش", "جایگزین «زیر ۱ دقیقه» اسلاید ۵", "audit (WS3)"),
    ]:
        why = "نیاز به تأیید انسانی؛ در جلسه کارشناس ثبت می‌شود" if key is None else f"{key.split(' ')[0]} → {probes.get(key, -1)}"
        m.append(Metric(name, definition, target, "—", "اندازه‌گیری نشد", why, ref))
    return m


def family_rows(rows: list[Row]) -> list[dict[str, str]]:
    """Per fault family (monitor): the cells of the report table, also written to metrics.json for GET /evaluation."""
    bench = [r for r in rows if r.set == "bench" and r.family]
    out = []
    for fam in ("F1", "F2", "F3", "F4", "F5"):
        rs = [r for r in bench if r.family == fam]
        if not rs:
            continue
        det = [r for r in rs if r.detected_monitor]
        t = [r.time_to_detect_s for r in det if r.time_to_detect_s is not None]
        e = [r.time_from_first_effect_s for r in det if r.time_from_first_effect_s is not None]
        imp_a = sum(r.impact_irr_alert or 0 for r in det)
        imp_t = sum(r.impact_irr_truth or 0 for r in det)
        sig = sorted({r.merged_signals for r in det if r.merged_signals})
        out.append({"family": fam, "scenarios": str(len(rs)), "detected": _pct(len(det), len(rs)),
                    "median_time_to_detect": _hours(statistics.median(t)) if t else "—",
                    "median_from_first_effect": _hours(statistics.median(e)) if e else "—",
                    "impact_ratio": f"{imp_a / imp_t:.3f}" if imp_t else "—", "signals": ", ".join(sig) or "—"})
    return out


def extra_tables(rows: list[Row]) -> str:
    lines = ["| خانواده | سناریو | کشف در پایش | میانه زمان تا کشف | میانه از اولین اثر | اثر مالی هشدار / واقعی | سیگنال‌ها |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {f['family']} | {f['scenarios']} | {f['detected']} | {f['median_time_to_detect']} | {f['median_from_first_effect']} | "
              f"{f['impact_ratio']} | {f['signals']} |" for f in family_rows(rows)]
    return "\n".join(lines)


def blind_section(rows: list[Row]) -> str:
    blind = [r for r in rows if r.set == "blind"]
    if not blind:
        return "مجموعه کور در `data/blind/` پیدا نشد؛ اجرا نشد.\n"
    faulty = [r for r in blind if r.family]
    clean = [r for r in blind if not r.family]
    det = [r for r in faulty if r.detected_monitor]
    t = [r.time_to_detect_s for r in det if r.time_to_detect_s is not None]
    return (f"- خطاهای کور: {len(faulty)}؛ کشف در پایش: {_pct(len(det), len(faulty))}\n"
            f"- میانه زمان تا کشف: {_hours(statistics.median(t)) if t else '—'}\n"
            f"- هشدار پیش از شروع خطا در سناریوهای معیوب: {sum(r.false_alarms for r in faulty)}\n"
            f"- سناریوی سالم کور: {len(clean)}؛ هشدار اشتباه روی آن‌ها: {sum(r.false_alarms for r in clean)}\n"
            "- شرح خطاها عمداً در این گزارش نیامده است (فقط صاحب WS4).\n")


# ------------------------------------------------------------------ data

def load_truth(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def bench_subscribers() -> int | None:
    """Subscribers per scenario of the bench data on disk (from a scenario manifest), None if unknown."""
    for m in sorted(BENCH_DATA.glob("*/manifest.json"))[:1]:
        return json.loads(m.read_text(encoding="utf-8")).get("subscribers")
    return None


def ensure_bench_data(regen: bool, subscribers: int | None = None) -> None:
    """subscribers: traffic volume (ROADMAP لا-۷); a value different from the data on disk regenerates it."""
    if subscribers is not None and bench_subscribers() != subscribers:
        regen = True
    if regen or not (BENCH_DATA / "ground_truth.jsonl").exists():
        sys.path.insert(0, str(ROOT))
        from sim import generate

        saved = generate.P["subscribers"]
        if subscribers is not None:
            generate.P["subscribers"] = subscribers
        print(f"generating bench scenarios ({generate.P['subscribers']} subscribers) …", file=sys.stderr)
        try:
            generate.generate_bench(DATA / "generated", generate.load_templates())
        finally:
            generate.P["subscribers"] = saved


def _git_rev() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def write_outputs(rows: list[Row], metrics: list[Metric], probes: dict[str, int], meta: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    # the same numbers as report.md, machine-readable, for GET /api/v1/evaluation (web /evaluation). Aggregates only:
    # nothing about the blind set beyond the lines report.md already prints.
    summary = {"meta": meta, "metrics": [asdict(m) for m in metrics], "families": family_rows(rows),
               "blind": [ln[2:] for ln in blind_section(rows).splitlines() if ln.startswith("- ")], "probes": probes}
    (out / "metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    # results.csv may be committed (docs/bench_results_*.csv); per-scenario blind rows carry the family and seed,
    # so they go to blind_results.csv, which is only for the WS4 owner and is never copied into docs/
    fields = list(asdict(rows[0]).keys()) if rows else ["set"]
    for name, part in (("results.csv", [r for r in rows if r.set != "blind"]), ("blind_results.csv", [r for r in rows if r.set == "blind"])):
        if name == "blind_results.csv" and not part:
            (out / name).unlink(missing_ok=True)
            continue
        with open(out / name, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=fields)
            w.writeheader()
            for r in part:
                w.writerow(asdict(r))
    table = ["| شاخص | تعریف عملیاتی | هدف | مقدار اندازه‌گیری‌شده | وضعیت | پایه | مرجع مقایسه |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    table += [f"| {m.name_fa} | {m.definition_fa} | {m.target_fa} | {m.value} | {m.status} | {m.n} | {m.reference} |" for m in metrics]
    probe_lines = "\n".join(f"- {k}: HTTP {v}" for k, v in probes.items())
    report = f"""# گزارش بنچمارک AEGIS

تولید خودکار با `make bench` — هیچ عددی دستی وارد نشده است. زمان اجرا {meta['ran_at']}، کامیت `{meta['git']}`،
نسخه مولد {meta['generator_version']}، embedder تیکت: {meta['embedder']}، API: {meta['api']}، مشترک در هر سناریو: {meta.get('subscribers') or '?'}.

**صداقت در گزارش:** این بنچمارک روی داده مصنوعی و شبیه‌ساز خودمان است؛ نتیجه «اثبات امکان‌پذیری» است، نه دقت در محیط واقعی.
عدد زیر هدف همان‌طور آمده است. شاخصی که endpoint آن هنوز ساخته نشده «اندازه‌گیری نشد» است و کد وضعیت HTTP دلیل آن است.

## شاخص‌ها (جدول PLAN «ارزیابی و بنچمارک»)

{chr(10).join(table)}

## به تفکیک خانواده خطا (پایش)

«اثر مالی هشدار / واقعی» نسبت مجموع اثر گزارش‌شده در هشدارها به اثر واقعی ground truth است. زمان تا کشف از لحظه شروع خطاست؛ «از اولین اثر» از نخستین رخداد آسیب‌دیده.

{extra_tables(rows)}

## مجموعه کور

{blind_section(rows)}
## وضعیت endpointهای وابسته

{probe_lines}

جزئیات هر سناریو: `bench/out/results.csv`.
"""
    (out / "report.md").write_text(report, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--regen", action="store_true", help="regenerate data/generated/bench first")
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--subscribers", type=int, default=None,
                    help="synthetic subscribers per scenario (default: the generator's; ROADMAP لا-۷ second volume)")
    args = ap.parse_args(argv)

    ensure_bench_data(args.regen, args.subscribers)
    client = make_client()
    rows: list[Row] = []
    truth = load_truth(BENCH_DATA / "ground_truth.jsonl")
    for t in sorted(truth, key=lambda t: t["scenario_id"]):
        rows.append(run_scenario(client, "bench", f"bench/{t['scenario_id']}", t))
        print(f"bench/{t['scenario_id']}: replay {rows[-1].replay_status}", file=sys.stderr)
    blind_truth = BLIND / "ground_truth.jsonl"
    if blind_truth.exists():
        for t in sorted(load_truth(blind_truth), key=lambda t: t["scenario_id"]):
            rows.append(run_scenario(client, "blind", f"blind/{t['scenario_id']}", t))
    probes = probe(client)
    embedder = "?"
    try:
        sys.path.insert(0, str(ROOT / "api"))
        from app.immune import current

        embedder = current().embedder if current() else "?"
    except Exception as e:  # noqa: BLE001 - remote API: embedder not visible locally
        print(f"embedder unknown: {e}", file=sys.stderr)
    meta = {"ran_at": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"), "git": _git_rev(),
            "generator_version": truth[0].get("generator_version", "?") if truth else "?", "embedder": embedder,
            "api": os.environ.get("AEGIS_API_URL", "in-process"), "subscribers": bench_subscribers()}
    metrics = aggregate(rows, probes)
    write_outputs(rows, metrics, probes, meta, args.out)
    print(f"wrote {args.out / 'report.md'} and {args.out / 'results.csv'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
