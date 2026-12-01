"""Evaluate the investigation agent and incident→test on the demo scenarios with the REAL model (WS2).

    cd api && python scripts/eval_agent.py                    # MODEL_MAIN (Qwen3), demo F1..F5
    cd api && python scripts/eval_agent.py --role compare     # MODEL_COMPARE (gpt-oss-120b), same scenarios

For every alert of every scenario: run the agent exactly as production does (same tools, budgets,
evidence check), then score it against the scenario's answer key. Only THIS script reads the key
(like bench/, never app/): the agent sees nothing but its read-only tools.

Scoring is automatic and conservative — a hypothesis counts as the true cause only if its text names
the fault's target (service id / sku / channel) or matches the family's key terms (MATCH below). Every
hypothesis is written to the report so a human can check each verdict.
Then, for the top correct hypothesis, the human confirmation is simulated (actor "human:eval", in a
throw-away memory store, never the database) and incident→test runs; its validation is recorded.

Refuses to run without ARVAN_BASE_URL/ARVAN_API_KEY: no number in the report comes from a fake model.
Output: <out>/eval_agent.json (one record per alert) and <out>/eval_agent.md (table + aggregates).
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]

# family → term groups; a hypothesis matches if every group has at least one term in its text
MATCH: dict[str, list[tuple[str, ...]]] = {
    "F1": [("صفر", "یک‌دهم", "ده برابر", "کمتر از کف", "زیر کف")],
    "F2": [("فهرست", "ثبت"), ("داخلی", "ترجیحی")],
    "F3": [("خرید اول", "تخفیف"), ("تمدید",)],
    "F4": [("تکرار", "دو بار", "دوبار", "تکراری", "callback"), ("پرداخت", "کسر", "callback")],
    "F5": [("کانال", "سایت", "وب"), ("تعرفه", "قیمت")],
}


def _norm(s: str) -> str:
    return s.replace("‌", " ").replace("ي", "ی").replace("ك", "ک")


def matches(cause: str, truth: dict) -> bool:
    text = _norm(cause)
    targets = [str(v) for v in (truth.get("target") or {}).values() if isinstance(v, str)]
    if any(t and t in cause for t in targets):
        return True
    groups = MATCH.get(truth.get("family") or "", [])
    return bool(groups) and all(any(_norm(term) in text for term in g) for g in groups)


@dataclass
class Record:
    scenario: str
    family: str | None
    alert_id: str
    alert_title: str
    model: str
    correct_rank: int | None
    hypotheses: list[dict]
    tool_calls: int
    dropped_unsupported_claims: int
    tokens_in: int = 0
    tokens_out: int = 0
    cost_irr: int | None = 0
    latency_s: float = 0.0
    test_valid: bool | None = None  # None = not attempted (no correct hypothesis)
    test_attempts: int | None = None
    test_title: str | None = None
    errors: list[str] = field(default_factory=list)


class Meter:
    """Audit sink that sums tokens and cost of llm.call entries (cost None if any price is unknown)."""

    def __init__(self) -> None:
        self.tokens_in = self.tokens_out = 0
        self.cost: int | None = 0

    def __call__(self, **kw: Any) -> None:
        if kw.get("action") != "llm.call":
            return
        self.tokens_in += kw.get("tokens_in", 0)
        self.tokens_out += kw.get("tokens_out", 0)
        if (kw.get("detail") or {}).get("cost_unknown"):
            self.cost = None
        elif self.cost is not None:
            self.cost += kw.get("cost_irr", 0)


def load_truth(data_root: Path) -> dict[str, dict]:
    path = data_root / "generated" / "demo" / "ground_truth.jsonl"
    return {json.loads(line)["scenario_id"]: json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()}


def evaluate(scenarios: list[str], data_root: Path, *, role: str = "main", complete=None, with_tests: bool = True) -> list[Record]:
    from app import llm
    from app.agent import Agent
    from app.agent.service import approved_rules
    from app.agent.tools import ScenarioSource
    from app.immune import service
    from app.memory import MemoryStore, propose_test
    from app.settings import settings

    saved_root, service.DATA_ROOT = service.DATA_ROOT, data_root
    truth = load_truth(data_root)
    complete = complete or partial(llm.complete_json_with_usage, role=role)
    model = settings.model_main if role == "main" else settings.model_compare
    records: list[Record] = []
    try:
        for sc in scenarios:
            t = truth.get(sc, {})
            src = ScenarioSource.replayed(f"demo/{sc}", None)
            for alert in src.alerts():
                meter = Meter()
                llm.set_audit_sink(meter)
                rec = Record(sc, t.get("family"), alert.alert_id, alert.title, model, None, [], 0, 0)
                try:
                    t0 = time.perf_counter()
                    inc = Agent(src, complete=complete).investigate(alert.alert_id)
                    rec.latency_s = round(time.perf_counter() - t0, 1)
                    rec.hypotheses = [h.model_dump() | {"matches_truth": matches(h.cause, t)} for h in inc.hypotheses]
                    rec.correct_rank = next((h["rank"] for h in rec.hypotheses if h["matches_truth"]), None)
                    rec.tool_calls, rec.dropped_unsupported_claims = inc.tool_calls_used, inc.dropped_unsupported_claims
                    if with_tests and rec.correct_rank is not None:
                        store = MemoryStore()
                        store.save_incident(inc)
                        confirmed = store.confirm(inc.incident_id, rec.correct_rank, "human:eval")
                        out = propose_test(confirmed, approved_rules(), complete=complete)
                        rec.test_valid = bool(out.proposed and not out.rejected and out.proposed.validation.valid)
                        rec.test_attempts = out.proposed.validation.attempts if out.proposed else None
                        rec.test_title = out.proposed.test.title if out.proposed else None
                        if out.rejected:
                            rec.errors.extend(out.feedback[-2:])
                except Exception as e:  # noqa: BLE001 - one bad alert must not stop the evaluation
                    rec.errors.append(f"{type(e).__name__}: {e}")
                finally:
                    llm.set_audit_sink(None)
                rec.tokens_in, rec.tokens_out, rec.cost_irr = meter.tokens_in, meter.tokens_out, meter.cost
                records.append(rec)
    finally:
        service.DATA_ROOT = saved_root
    return records


def _pct(k: int, n: int) -> str:
    return f"{k}/{n} ({100 * k // n}٪)" if n else "—"


def report(records: list[Record], meta: dict) -> str:
    """Markdown. Per family: the alert whose correct rank is best counts (a fault may raise several alerts)."""
    note = f"اجرا: {meta['at']} · کد: {meta['git']} · تطبیق علت خودکار است؛ همه فرضیه‌ها در فایل json برای بازبینی انسانی آمده‌اند."
    lines = [f"# ارزیابی ایجنت — {meta['model']}", "", note, ""]
    lines += ["| سناریو | هشدار | رتبه علت درست | فرضیه ۱ | ابزار | حذف بی‌شاهد | توکن ورودی/خروجی | هزینه (ریال) | زمان (ث) | تست معتبر |",
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in records:
        top = r.hypotheses[0]["cause"] if r.hypotheses else "—"
        test = "—" if r.test_valid is None else ("بله" if r.test_valid else "خیر") + (f" ({r.test_attempts} تلاش)" if r.test_attempts else "")
        cost = "نامعلوم" if r.cost_irr is None else f"{r.cost_irr:,}"
        lines.append(f"| {r.scenario} | {r.alert_id} | {r.correct_rank or '—'} | {top[:60]} | {r.tool_calls} | {r.dropped_unsupported_claims} | "
                     f"{r.tokens_in:,}/{r.tokens_out:,} | {cost} | {r.latency_s} | {test} |")
    fams: dict[str, list[Record]] = {}
    for r in records:
        if r.family:
            fams.setdefault(r.family, []).append(r)
    best = {f: min((x.correct_rank for x in rs if x.correct_rank), default=None) for f, rs in fams.items()}
    n = len(best)
    tested = [r for r in records if r.test_valid is not None]
    costs = [r.cost_irr for r in records if r.cost_irr is not None]
    lines += ["", "## خلاصه", "",
              f"- علت درست در رتبه ۱: {_pct(sum(1 for v in best.values() if v == 1), n)} خانواده خطا",
              f"- علت درست در ۳ فرضیه اول: {_pct(sum(1 for v in best.values() if v), n)} خانواده خطا",
              f"- تست ساخته‌شده معتبر (buggy شکست، fixed و normal عبور): {_pct(sum(1 for r in tested if r.test_valid), len(tested))}",
              f"- ادعای بی‌شاهد حذف‌شده: {sum(r.dropped_unsupported_claims for r in records)} در {len(records)} پرونده",
              f"- میانگین هزینه هر پرونده: {sum(costs) // len(costs):,} ریال" if costs else "- هزینه: نامعلوم",
              f"- میانگین زمان هر پرونده: {sum(r.latency_s for r in records) / len(records):.1f} ثانیه" if records else ""]
    errs = [r for r in records if r.errors]
    if errs:
        lines += ["", "## خطاها", ""] + [f"- {r.scenario}/{r.alert_id}: {'؛ '.join(r.errors)[:300]}" for r in errs]
    return "\n".join(lines) + "\n"


def _git() -> str:
    try:
        import subprocess

        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    except Exception:  # noqa: BLE001
        return "unknown"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--scenarios", nargs="+", default=["F1", "F2", "F3", "F4", "F5"])
    ap.add_argument("--role", choices=["main", "compare"], default="main")
    ap.add_argument("--data-root", type=Path, default=ROOT / "data")
    ap.add_argument("--out", type=Path, default=ROOT / "api" / "scripts" / "out")
    ap.add_argument("--no-tests", action="store_true", help="skip incident→test")
    ap.add_argument("--env", default=str(ROOT / ".env"))
    args = ap.parse_args(argv)

    sys.path[:0] = [str(ROOT / "api"), str(ROOT)]
    from probe_arvan import load_env

    load_env(Path(args.env))
    if not os.environ.get("ARVAN_BASE_URL") or not os.environ.get("ARVAN_API_KEY"):
        print("ARVAN_BASE_URL / ARVAN_API_KEY not set: this evaluation only runs against the real gateway", file=sys.stderr)
        return 2
    if not (args.data_root / "generated" / "demo" / "ground_truth.jsonl").exists():
        print("no demo data: run `make seed` first", file=sys.stderr)
        return 2

    records = evaluate(args.scenarios, args.data_root, role=args.role, with_tests=not args.no_tests)
    meta = {"model": records[0].model if records else args.role, "at": datetime.now(UTC).isoformat(timespec="seconds"), "git": _git()}
    args.out.mkdir(parents=True, exist_ok=True)
    stem = "eval_agent" if args.role == "main" else "eval_agent_compare"
    (args.out / f"{stem}.json").write_text(json.dumps({"meta": meta, "records": [asdict(r) for r in records]}, ensure_ascii=False, indent=1),
                                           encoding="utf-8")
    md = report(records, meta)
    (args.out / f"{stem}.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
