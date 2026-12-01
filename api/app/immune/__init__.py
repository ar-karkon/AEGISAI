"""Monitoring (Immune) — WS4. Public interface for other workstreams:

    replay(dataset, until=None) -> ReplayResult     run detection over a generated feed
    open_alerts() -> list[schemas.Alert]            alerts of the last replay still open (WS2 agent)
    alert_mismatches(alert_id) -> list[Mismatch]    expected vs actual per event behind an alert

State lives in memory until WS3's tables exist; then `_STATE` is replaced by the `alerts` table.
"""

from __future__ import annotations

from .service import alert_mismatches, current, open_alerts, replay, resolve_dataset

__all__ = ["alert_mismatches", "current", "open_alerts", "replay", "resolve_dataset"]
