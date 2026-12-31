"""Runs an AI-society panel in the background and keeps its state on disk (data/generated/society, not in git).

A panel is hundreds of gateway calls and takes minutes, so POST answers at once and the page polls GET. The state is a
JSON file per panel, so it survives a restart and is the same for every API process. The panel id is a hash of the
request and the model: asking for the same panel again returns the stored result, and a run that died is resumed from
the answer cache without paying for the calls already made.

This is a thread in the API process on purpose: the jobs table (WS3) has no place for a result this size, and a new
table is their decision. Moving it to the worker later only changes `start()`.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from ..schemas import (
    JobState,
    SocietyMemory,
    SocietyPanelRequest,
    SocietyPanelRun,
    SocietyPanelSummary,
    SocietyPanelVariantSummary,
)
from ..settings import settings
from . import model as m
from .panel import AnswerCache, Complete, cache_model_name, run_panel
from .recall import Recall

STALE_S = 300  # a «running» file nobody has touched for this long belongs to a process that died
COMPLETE: Complete | None = None  # tests put a fake model here; None = the real gateway

_EXEC = ThreadPoolExecutor(max_workers=1, thread_name_prefix="society-panel")  # one panel at a time
_ACTIVE: set[str] = set()
_LOCK = threading.Lock()


class GatewayMissing(RuntimeError):
    pass


def gateway_ready() -> bool:
    return COMPLETE is not None or bool(settings.arvan_base_url and settings.arvan_api_key)


def store_dir() -> Path:
    d = Path(os.environ.get("AEGIS_SOCIETY_DIR", "") or m.REPO / "data" / "generated" / "society")
    (d / "panels").mkdir(parents=True, exist_ok=True)
    return d


def model_name() -> str:
    return "injected" if COMPLETE is not None else cache_model_name()


def recall() -> Recall:
    return Recall(store_dir() / "memory.sqlite")


def panel_id(req: SocietyPanelRequest) -> str:
    """The request, the model, and what the society remembered at the time: a launch in between makes it a new panel."""
    remembered = recall().version(req.seed, req.variants[0].offer.operator) if req.use_memory else ""
    body = f"{model_name()}\x00{req.model_dump_json()}\x00{remembered}"
    return "PNL-" + hashlib.sha256(body.encode()).hexdigest()[:12]


def _path(pid: str) -> Path:
    return store_dir() / "panels" / f"{pid}.json"


def read(pid: str) -> SocietyPanelRun | None:
    p = _path(pid)
    return SocietyPanelRun.model_validate_json(p.read_text(encoding="utf-8")) if p.exists() else None


def _write(run: SocietyPanelRun) -> None:
    p = _path(run.panel_id)
    tmp = p.with_suffix(f".{threading.get_ident()}.tmp")
    tmp.write_text(run.model_dump_json(), encoding="utf-8")
    tmp.replace(p)  # atomic: a reader sees the old file or the new one, never half of one


def _work(pid: str, req: SocietyPanelRequest) -> None:
    last = [0.0]

    def progress(done: int, total: int) -> None:
        if time.monotonic() - last[0] < 1.0 and done < total:
            return
        last[0] = time.monotonic()
        _write(SocietyPanelRun(panel_id=pid, state=JobState.running, progress_bp=min(9900, done * 10000 // max(total, 1)),
                               calls_done=done, calls_total=total))

    try:
        progress(0, req.n_agents * req.rounds * len(req.variants))
        result = run_panel(req, complete=COMPLETE, cache=AnswerCache(store_dir() / "answers.sqlite"), model_name=model_name(),
                           on_progress=progress, recall=recall())
        calls = result.calls_new + result.calls_cached
        _write(SocietyPanelRun(panel_id=pid, state=JobState.done, progress_bp=10000, calls_done=calls, calls_total=calls, result=result))
    except Exception as e:  # noqa: BLE001 - the page must see why the run stopped
        _write(SocietyPanelRun(panel_id=pid, state=JobState.failed, error=f"{type(e).__name__}: {str(e)[:300]}"))
    finally:
        with _LOCK:
            _ACTIVE.discard(pid)


def start(req: SocietyPanelRequest, *, wait: bool = False) -> SocietyPanelRun:
    """Return the stored panel if it is done or still running; otherwise start it (or run it here when wait=True)."""
    pid = panel_id(req)
    with _LOCK:
        existing = read(pid)
        if existing is not None:
            fresh = time.time() - _path(pid).stat().st_mtime < STALE_S
            complete = existing.state == JobState.done and existing.result is not None and existing.result.calls_failed == 0
            if complete or pid in _ACTIVE or (existing.state in (JobState.queued, JobState.running) and fresh):
                return existing  # a finished panel with unanswered agents is run again: only those calls reach the model
        if not gateway_ready():
            raise GatewayMissing
        queued = SocietyPanelRun(panel_id=pid, state=JobState.queued, calls_total=req.n_agents * req.rounds * len(req.variants))
        _write(queued)
        _ACTIVE.add(pid)
    if wait:
        _work(pid, req)
        done = read(pid)
        assert done is not None
        return done
    _EXEC.submit(_work, pid, req)
    return queued


def recent(limit: int = 10) -> list[SocietyPanelSummary]:
    """Finished panels, newest first, without the agents."""
    out = []
    for p in sorted((store_dir() / "panels").glob("PNL-*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        run = SocietyPanelRun.model_validate_json(p.read_text(encoding="utf-8"))
        if run.state != JobState.done or run.result is None:
            continue
        r = run.result
        out.append(SocietyPanelSummary(
            panel_id=run.panel_id, finished_at=datetime.fromtimestamp(p.stat().st_mtime, UTC), n_agents=r.n_agents, rounds=r.rounds,
            model=r.model, calibrated=r.calibrated,
            variants=[SocietyPanelVariantSummary(label=v.label, offer=v.offer, n_answered=v.n_answered, adoption=v.adoption,
                                                 calibrated_adoption=v.calibrated_adoption, verdict=v.verdict.verdict if v.verdict else None)
                      for v in r.variants]))
        if len(out) >= limit:
            break
    return out


class NotLaunchable(RuntimeError):
    pass


def memory(seed: int, operator: str) -> SocietyMemory:
    return SocietyMemory(seed=seed, operator=operator, launches=recall().launches(seed, operator))


def launch(pid: str, variant_label: str, actor: str) -> SocietyMemory:
    """A human says this variant was launched: from now on the agents remember what they did with it."""
    run = read(pid)
    if run is None:
        raise LookupError(pid)
    if run.state != JobState.done or run.result is None:
        raise NotLaunchable("panel is not finished")
    variant = next((v for v in run.result.variants if v.label == variant_label), None)
    if variant is None:
        raise NotLaunchable(f"no variant {variant_label!r} in this panel")
    recall().commit(run.result.seed, pid, variant, actor)
    return memory(run.result.seed, variant.offer.operator)


def forget(seed: int, operator: str) -> SocietyMemory:
    recall().clear(seed, operator)
    return memory(seed, operator)
