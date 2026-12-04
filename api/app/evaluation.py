"""GET /api/v1/evaluation — the measured numbers for the web «ارزیابی» page (WS5 لو-۴; proposed for WS3 review).

Reads only files the evaluation scripts write; computes nothing new for display and never reads ground truth:
- `make bench`            → <AEGIS_EVAL_DIR>/metrics.json   (bench/run.py; same numbers as report.md)
- scripts/eval_agent.py   → eval_agent.json, eval_agent_compare.json, in AEGIS_EVAL_DIR or api/scripts/out
  (per-alert records; aggregated here the way eval_agent.report() does: per family, the best alert counts)

A file that is not there yet leaves its part null/empty, so the page shows «اندازه‌گیری نشده», never a number.
AEGIS_EVAL_DIR defaults to the repo's bench/out; in compose it must be mounted read-only into the api service.
"""

from __future__ import annotations

import json
import os
import statistics
from pathlib import Path
from typing import Any

from fastapi import APIRouter

from .schemas import AgentEvalSummary, BenchSummary, EvalFamily, EvalMetric, EvaluationReport

REPO = Path(__file__).resolve().parents[2]
router = APIRouter()


def eval_dir() -> Path:
    return Path(os.environ.get("AEGIS_EVAL_DIR", REPO / "bench" / "out"))


def _rel(p: Path) -> str:
    try:
        return str(p.resolve().relative_to(REPO))
    except ValueError:
        return str(p)


def _load(p: Path) -> Any | None:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def bench_summary(path: Path) -> BenchSummary | None:
    d = _load(path)
    if not isinstance(d, dict) or "metrics" not in d:
        return None
    meta = d.get("meta") or {}
    m_fields = {"name": "name_fa", "definition": "definition_fa", "target": "target_fa", "value": "value", "status": "status",
                "basis": "n", "reference": "reference"}
    metrics = [EvalMetric(**{k: str(m.get(src, "")) for k, src in m_fields.items()}) for m in d["metrics"]]
    return BenchSummary(ran_at=str(meta.get("ran_at", "")), git=str(meta.get("git", "")), api=str(meta.get("api", "")),
                        embedder=str(meta.get("embedder", "")), generator_version=str(meta.get("generator_version", "")),
                        metrics=metrics, families=[EvalFamily(**f) for f in d.get("families", [])],
                        blind=[str(x) for x in d.get("blind", [])])


def agent_summary(path: Path, role: str) -> AgentEvalSummary | None:
    d = _load(path)
    if not isinstance(d, dict) or not isinstance(d.get("records"), list):
        return None
    recs: list[dict] = d["records"]
    meta = d.get("meta") or {}
    best: dict[str, int | None] = {}
    for r in recs:
        fam = r.get("family")
        if not fam:
            continue
        rank = r.get("correct_rank")
        cur = best.get(fam)
        best[fam] = rank if cur is None else (cur if rank is None else min(cur, rank))
    tried = [r for r in recs if r.get("test_valid") is not None]
    lat = [float(r["latency_s"]) for r in recs if r.get("latency_s") is not None]
    costs = [r.get("cost_irr") for r in recs]
    return AgentEvalSummary(
        role=role, model=str(meta.get("model", "")), ran_at=str(meta.get("at", "")), git=str(meta.get("git", "")),
        alerts=len(recs), families=len(best), top1_families=sum(1 for v in best.values() if v == 1),
        top3_families=sum(1 for v in best.values() if v is not None and v <= 3), tests_tried=len(tried),
        tests_valid=sum(1 for r in tried if r["test_valid"]),
        dropped_unsupported_claims=sum(int(r.get("dropped_unsupported_claims") or 0) for r in recs),
        median_latency_s=round(statistics.median(lat), 1) if lat else None,
        median_cost_irr=int(statistics.median(costs)) if costs and all(c is not None for c in costs) else None,
    )


def build_report(base: Path, agent_dirs: list[Path]) -> EvaluationReport:
    rep = EvaluationReport()
    sources: list[str] = []
    mp = base / "metrics.json"
    rep.bench = bench_summary(mp)
    if rep.bench:
        sources.append(_rel(mp))
    for stem, role in (("eval_agent", "main"), ("eval_agent_compare", "compare")):
        for d in agent_dirs:
            s = agent_summary(d / f"{stem}.json", role)
            if s:
                rep.agents.append(s)
                sources.append(_rel(d / f"{stem}.json"))
                break
    rep.sources = sources
    return rep


@router.get("/api/v1/evaluation", response_model=EvaluationReport)
def get_evaluation() -> EvaluationReport:
    base = eval_dir()
    committed = REPO / "docs" / "results"  # `make results` / `make eval` copies (ع-۲۱); used when no fresh run is mounted
    if not (base / "metrics.json").exists() and (committed / "bench_metrics.json").exists():
        rep = build_report(committed, [base, REPO / "api" / "scripts" / "out", committed])
        rep.bench = bench_summary(committed / "bench_metrics.json")
        rep.sources = [_rel(committed / "bench_metrics.json"), *[s for s in rep.sources if not s.endswith("metrics.json")]]
        return rep
    return build_report(base, [base, REPO / "api" / "scripts" / "out", committed])
