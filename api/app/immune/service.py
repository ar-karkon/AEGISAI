"""Replay orchestration and the in-memory state behind the immune endpoints."""

from __future__ import annotations

import os
import re
import threading
from datetime import datetime
from pathlib import Path

from app import schemas

from .complaints import ComplaintWatcher, pick_embedder
from .detector import Detector, Mismatch, Params, ReplayResult
from .ingest import load_feed
from .reference import load_reference

DATA_ROOT = Path(os.environ.get("AEGIS_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
# demo/<name>, bench/<name>: `make seed`; faults/<id>: the fault panel (app/faults.py);
# blind/<name>: the WS4 owner's hidden set
_DATASET = re.compile(r"^(demo|bench|faults|blind)/[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")

_LOCK = threading.Lock()
_STATE: dict[str, ReplayResult | str | None] = {"dataset": None, "result": None}


def resolve_dataset(name: str) -> Path:
    if not _DATASET.fullmatch(name):
        raise ValueError("dataset must look like demo/F2, bench/S07, faults/FX-001 or blind/<name>")
    base = DATA_ROOT / ("blind" if name.startswith("blind/") else "generated")
    path = (base / name.removeprefix("blind/")) if name.startswith("blind/") else base / name
    if not (path / "events.jsonl").exists():
        raise FileNotFoundError(f"{name}: no events.jsonl (run `make seed`)")
    return path


def replay(dataset: str, until: datetime | None = None, params: Params | None = None,
           store: bool = True) -> tuple[ReplayResult, int, int]:
    """Returns (result, duplicates dropped, rejected records). store=False leaves the served state alone."""
    path = resolve_dataset(dataset)
    feed = load_feed(path)
    embed, name = pick_embedder()
    det = Detector(load_reference(path), ComplaintWatcher(embed, name), params)
    clock = det.run(feed, until)
    result = det.result(clock)
    if store:
        with _LOCK:
            _STATE["dataset"], _STATE["result"] = dataset, result
    return result, feed.duplicates_dropped, len(feed.rejected)


def current_dataset() -> str | None:
    return _STATE["dataset"]  # type: ignore[return-value]


def current() -> ReplayResult | None:
    return _STATE["result"]  # type: ignore[return-value]


def open_alerts() -> list[schemas.Alert]:
    r = current()
    return [a for a in r.alerts if a.state == schemas.AlertState.open] if r else []


def alert_mismatches(alert_id: str) -> list[Mismatch]:
    r = current()
    return list(r.mismatches_by_alert.get(alert_id, [])) if r else []
