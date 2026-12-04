"""Latency and throughput of POST /api/v1/rehearsals at about 1000, 5000 and 20000 tests (ROADMAP لا-۱۰).

The demo ruleset makes 1704 tests. Bigger runs use copies of its approved rules under new ids (same clauses,
same templates), each copy with its own seed share, until the generated count reaches the target. Times are
measured end to end through the HTTP API in process (TestClient), with the database backend when Postgres is
reachable (results are stored, as in production) or the memory backend otherwise; the backend is printed.

    cd api && python scripts/perf_rehearsal.py [--targets 1000 5000 20000] [--repeat 3] [--out ../docs/perf_rehearsal.md]
"""

from __future__ import annotations

import argparse
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "api"), str(ROOT)]


def ruleset_for(target: int):
    from app.rehearsal.generator import generate_tests
    from app.rehearsal.ruleset_demo import demo_ruleset

    base = demo_ruleset()
    approved = [r for r in base.rules if r.status == "approved"] if hasattr(base.rules[0], "status") else list(base.rules)
    per_rule = {r.rule_id: len(generate_tests(base.model_copy(update={"rules": [r]}))[0]) for r in approved}
    rules, n, k = [], 0, 0
    while n < target:
        r = approved[k % len(approved)]
        copy = r.model_copy(update={"rule_id": f"{r.rule_id}" if k < len(approved) else f"{r.rule_id}-C{k // len(approved)}"})
        rules.append(copy)
        n += per_rule[r.rule_id]
        k += 1
    return base.model_copy(update={"id": f"RS-PERF-{target}", "version": 100000 + target, "rules": rules, "locked": True, "locked_by": "human:perf"})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--targets", type=int, nargs="+", default=[1000, 5000, 20000])
    ap.add_argument("--repeat", type=int, default=3)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)

    from fastapi.testclient import TestClient

    from app.main import app
    from app.rehearsal.store import get_backend

    c = TestClient(app)
    backend = type(get_backend()).__name__
    rows = []
    for target in args.targets:
        rs = ruleset_for(target)
        times, count = [], None
        for _ in range(args.repeat):
            t0 = time.perf_counter()
            r = c.post("/api/v1/rehearsals", json={"ruleset": rs.model_dump(mode="json", by_alias=True), "sut_version": "buggy"})
            if r.status_code != 201:
                print(f"{target}: HTTP {r.status_code} {r.text[:300]}", file=sys.stderr)
                return 1
            rep = c.get(f"/api/v1/rehearsals/{r.json()['result_ref']}/report").json()
            times.append(time.perf_counter() - t0)
            count = sum(rep["counts"].values())
        med = statistics.median(times)
        rows.append((target, count, len(rs.rules), med, min(times), max(times), count / med))
        print(f"target {target}: {count} tests, {len(rs.rules)} rules, median {med:.2f}s, {count / med:.0f} tests/s", file=sys.stderr)

    lines = ["| هدف | تست اجراشده | قاعده | میانه (ث) | کمینه (ث) | بیشینه (ث) | تست در ثانیه |", "| --- | --- | --- | --- | --- | --- | --- |"]
    lines += [f"| {t} | {n} | {k} | {m:.2f} | {lo:.2f} | {hi:.2f} | {tp:.0f} |" for t, n, k, m, lo, hi, tp in rows]
    md = (f"اجرای `api/scripts/perf_rehearsal.py`، backend: `{backend}`، تکرار: {args.repeat}، "
          f"POST /rehearsals تا دریافت گزارش (buggy، هر پنج کلید خطا).\n\n" + "\n".join(lines) + "\n")
    print(md)
    if args.out:
        args.out.write_text(md, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
