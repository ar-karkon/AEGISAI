"""Fill the table of docs/RESULTS.md from the evaluation outputs (ROADMAP ع-۲۱). No number is typed by hand.

Inputs, all committed in docs/results/ (a file that is missing leaves its rows «اندازه‌گیری نشده»):
    bench_metrics.json        `make bench` → bench/out/metrics.json, copied by `make results`
    bench_metrics_volume.json the same bench at a second traffic volume (ROADMAP لا-۷):
                              `python -m bench.run --subscribers N --out bench/out_volume`, copied by `make results`
    eval_agent.json           `make eval` (scripts/eval_agent.py --out docs/results), main model
    eval_agent_compare.json   same, compare model

    python api/scripts/results.py            # rewrite the table between the results markers
    python api/scripts/results.py --check    # exit 1 if the table is stale (CI)

Row ids are stable: the deck and the video cite them («RESULTS ردیف ۳-الف»).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "api"), str(ROOT)]

from app.evaluation import agent_summary, bench_summary

RESULTS = ROOT / "docs" / "RESULTS.md"
SRC = ROOT / "docs" / "results"
START, END = "<!-- results:start -->", "<!-- results:end -->"
NOT = "**اندازه‌گیری نشده**"
_FA = str.maketrans("0123456789%", "۰۱۲۳۴۵۶۷۸۹٪")


def fa(s: str | float) -> str:
    """ASCII digits → Persian; decimal point → ٫; thousands comma → ٬. Text and ids in backticks stay as they are."""
    parts = re.split(r"(`[^`]*`)", str(s))
    out = []
    for p in parts:
        if p.startswith("`"):
            out.append(p)
            continue
        p = re.sub(r"(?<=\d)\.(?=\d)", "٫", p)
        p = re.sub(r"(?<=\d),(?=\d{3})", "٬", p)
        out.append(re.sub(r"(?<![A-Za-z])\d+", lambda m: m.group(0).translate(_FA), p).replace("%", "٪"))
    return "".join(out)


def _bench_source() -> tuple[str, str]:
    """(report file to cite, commit) for the bench rows."""
    server = ROOT / "docs" / "bench_report.md"
    return ("docs/bench_report.md" if server.exists() else "docs/bench_report_local.md"), ""


def rows() -> list[tuple[str, str, str, str, str, str]]:
    """(id, metric, target, value, source, commit)."""
    out: list[tuple[str, str, str, str, str, str]] = []
    b = bench_summary(SRC / "bench_metrics.json")
    report, _ = _bench_source()
    git = f"`{b.git}`" if b else "—"
    m = {x.name: x for x in b.metrics} if b else {}

    def bench_row(rid: str, name: str, label: str, value_of=None) -> None:
        x = m.get(name)
        if x is None or x.status == "اندازه‌گیری نشد":
            why = f"({fa(x.basis)})" if x else "(اجرای بنچمارک در `docs/results/` نیست)"
            out.append((rid, label, x.target if x else "—", f"{NOT} {why}", "—", "—"))
            return
        value = value_of(x) if value_of else f"**{fa(x.value)}**" + ("" if x.status == "برآورده" else f" ({x.status})")
        out.append((rid, label, x.target, value, f"`{report}`، ردیف «{name}»", git))

    bench_row("۱", "کشف پیش از عرضه", "کشف پیش از عرضه (F1 و F4 روی نسخه buggy «متوقف»)",
              lambda x: f"**{fa(x.value)}**؛ " + fa(re.search(r"توقف اشتباه روی normal: [^؛]+", x.basis).group(0)
                                                   if "توقف اشتباه" in x.basis else ""))
    tests = re.search(r"تست در هر پیش‌آزمون: ([^؛|]+)", m["کشف پیش از عرضه"].basis) if "کشف پیش از عرضه" in m else None
    out.append(("۱-الف", "تعداد تست در هر پیش‌آزمون (قاعده‌نامه دمو `RS-07-DEMO`)", "بیش از ۱۰۰۰",
                f"**{fa(re.sub(r'\d{4,}', lambda d: f'{int(d.group(0)):,}', tests.group(1).strip()))} تست**" if tests else NOT,
                f"`{report}`، ردیف «کشف پیش از عرضه»، ستون پایه" if tests else "—", git if tests else "—"))
    bench_row("۲", "هشدار اشتباه", "هشدار اشتباه (۵ سناریوی سالم × ۳۰ روز)")
    bench_row("۳", "تأخیر کشف پس از عرضه", "میانه تأخیر کشف پس از عرضه (F2، F3، F5)")
    fams = {f.family: f for f in b.families} if b else {}
    f2 = fams.get("F2")
    out.append(("۳-الف", "F2 (خدمت داخلی ثبت‌نشده) در پایش", "—",
                f"کشف **{fa(f2.detected)}**؛ میانه **{fa(f2.median_time_to_detect)}** از شروع خطا" if f2 else NOT,
                f"`{report}`، جدول «به تفکیک خانواده خطا»، ردیف F2" if f2 else "—", git if f2 else "—"))
    # لا-۷: the same bench at a second traffic volume, reported beside the default, never instead of it
    vol = SRC / "bench_metrics_volume.json"
    bv = bench_summary(vol) if vol.exists() else None
    if bv:
        subs = json.loads(vol.read_text(encoding="utf-8")).get("meta", {}).get("subscribers")
        mv = {x.name: x for x in bv.metrics}
        fv = {f.family: f for f in bv.families}
        at = f" با {fa(f'{subs:,}')} مشترک" if subs else " در حجم دوم"
        vsrc, vgit = "`docs/bench_report_volume.md`", f"`{bv.git}`"
        for rid, name, label in (("۲-ب", "هشدار اشتباه", f"هشدار اشتباه{at}"),
                                 ("۳-ب", "تأخیر کشف پس از عرضه", f"میانه تأخیر کشف پس از عرضه{at}")):
            x = mv.get(name)
            if x and x.status != "اندازه‌گیری نشد":
                out.append((rid, label, x.target, f"**{fa(x.value)}**" + ("" if x.status == "برآورده" else f" ({x.status})"),
                            f"{vsrc}، ردیف «{name}»", vgit))
        if "F2" in fv:
            out.append(("۳-ج", f"F2 در پایش{at}", "—",
                        f"کشف **{fa(fv['F2'].detected)}**؛ میانه **{fa(fv['F2'].median_time_to_detect)}** از شروع خطا؛ "
                        f"سیگنال‌ها: {fv['F2'].signals}", f"{vsrc}، جدول «به تفکیک خانواده خطا»، ردیف F2", vgit))
    ratios = [f"{k}: {fa(v.impact_ratio)}" for k, v in sorted(fams.items()) if v.impact_ratio not in ("", "—")]
    out.append(("۴", "نسبت اثر مالی (اثر ریالی هشدار ÷ اثر واقعی)", "نزدیک ۱", f"**{' · '.join(ratios)}**" if ratios else NOT,
                f"`{report}`، جدول «به تفکیک خانواده خطا»، ستون «اثر مالی هشدار / واقعی»" if ratios else "—",
                git if ratios else "—"))

    for rid_main, role in (("main", "main"), ("compare", "compare")):
        a = agent_summary(SRC / ("eval_agent.json" if role == "main" else "eval_agent_compare.json"), role)
        src = f"`docs/results/{'eval_agent' if role == 'main' else 'eval_agent_compare'}.json`"
        ids = ("۵", "۶", "۵-الف", "۵-ب", "۵-ج") if role == "main" else ("۸", "۸-الف", "۸-ب", "۸-ج", "۸-د")
        who = "ایجنت" if role == "main" else "ایجنت با مدل مقایسه"
        if role == "compare":
            blind = b.blind if b else []
            out.append(("۷", "مجموعه کور", "—", ("؛ ".join(fa(x) for x in blind) if blind else f"{NOT} (`data/blind/` در اجرای بنچمارک نبود)"),
                        f"`{report}`، بخش «مجموعه کور»" if blind else "—", git if blind else "—"))
        if a is None or not a.families:
            why = "(کلید درگاه آروان هنوز نیست: `make eval` پس از ع-۱)"
            for rid, label, target in zip(ids, (f"{who}: علت درست در رتبه ۱ (top-1)", f"{who}: نرخ تست معتبر حادثه به تست",
                                                f"{who}: علت درست در ۳ فرضیه اول", f"{who}: میانه زمان تحقیق",
                                                f"{who}: میانه هزینه هر تحقیق"),
                                          ("۶۰٪ یا بیشتر", "۶۰٪ یا بیشتر", "۷۰٪ یا بیشتر", "—", "—"), strict=True):
                out.append((rid, label, target, f"{NOT} {why}", "—", "—"))
            continue
        g = f"`{a.git}`"
        model = f" ({a.model})"
        out.append((ids[0], f"{who}{model}: علت درست در رتبه ۱ (top-1)", "۶۰٪ یا بیشتر",
                    f"**{fa(a.top1_families)} از {fa(a.families)}** خانواده خطا", src, g))
        out.append((ids[1], f"{who}{model}: نرخ تست معتبر حادثه به تست", "۶۰٪ یا بیشتر",
                    f"**{fa(a.tests_valid)} از {fa(a.tests_tried)}**" if a.tests_tried else NOT, src, g))
        out.append((ids[2], f"{who}{model}: علت درست در ۳ فرضیه اول", "۷۰٪ یا بیشتر",
                    f"**{fa(a.top3_families)} از {fa(a.families)}** خانواده خطا", src, g))
        out.append((ids[3], f"{who}{model}: میانه زمان تحقیق", "—",
                    f"**{fa(a.median_latency_s)} ثانیه**" if a.median_latency_s is not None else NOT, src, g))
        out.append((ids[4], f"{who}{model}: میانه هزینه هر تحقیق", "—",
                    f"**{fa(f'{a.median_cost_irr:,}')} ریال**" if a.median_cost_irr is not None else NOT, src, g))

    return out


def table() -> str:
    head = ["| # | شاخص | هدف | مقدار | منبع | کامیت |", "| --- | --- | --- | --- | --- | --- |"]
    return "\n".join([START, *head, *(f"| {' | '.join(r)} |" for r in rows()), END])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    text = RESULTS.read_text(encoding="utf-8")
    if START not in text or END not in text:
        print(f"{RESULTS}: markers {START} … {END} missing", file=sys.stderr)
        return 2
    new = text[:text.index(START)] + table() + text[text.index(END) + len(END):]
    if args.check:
        if new != text:
            print("docs/RESULTS.md is stale: run `make results`", file=sys.stderr)
            return 1
        print("docs/RESULTS.md table matches docs/results/")
        return 0
    RESULTS.write_text(new, encoding="utf-8")
    print(f"wrote {RESULTS.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
