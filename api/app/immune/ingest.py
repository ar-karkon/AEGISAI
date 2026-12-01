"""Ingestion: read a scenario's feed, validate every record against the contract, drop re-sends.

Only files a monitoring system could legitimately see are opened (see sim/generate.py docstring).
ground truth and ticket labels live outside scenario dirs and are never read here.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import ValidationError

from app import schemas


@dataclass
class Rejected:
    line: int
    file: str
    reason: str


@dataclass
class Feed:
    events: list[schemas.Event] = field(default_factory=list)  # sorted by (ingested_at, event_id)
    tickets: list[schemas.Ticket] = field(default_factory=list)  # sorted by (created_at, ticket_id)
    duplicates_dropped: int = 0
    rejected: list[Rejected] = field(default_factory=list)


def _jsonl(path: Path):
    with open(path, encoding="utf-8") as f:
        for no, line in enumerate(f, start=1):
            if line.strip():
                yield no, line


def load_feed(scenario_dir: Path) -> Feed:
    feed = Feed()
    seen: set[str] = set()
    for no, line in _jsonl(scenario_dir / "events.jsonl"):
        try:
            ev = schemas.Event.model_validate_json(line)
        except ValidationError as e:
            feed.rejected.append(Rejected(no, "events.jsonl", e.errors()[0]["msg"]))
            continue
        if ev.occurred_at.tzinfo is None or ev.ingested_at < ev.occurred_at:
            feed.rejected.append(Rejected(no, "events.jsonl", "naive time or ingested before occurred"))
            continue
        if ev.event_id in seen:
            feed.duplicates_dropped += 1
            continue
        seen.add(ev.event_id)
        feed.events.append(ev)
    feed.events.sort(key=lambda e: (e.ingested_at, e.event_id))

    tickets_path = scenario_dir / "tickets.jsonl"
    if tickets_path.exists():
        seen_t: set[str] = set()
        for no, line in _jsonl(tickets_path):
            try:
                t = schemas.Ticket.model_validate_json(line)
            except ValidationError as e:
                feed.rejected.append(Rejected(no, "tickets.jsonl", e.errors()[0]["msg"]))
                continue
            if t.ticket_id in seen_t:
                feed.duplicates_dropped += 1
                continue
            seen_t.add(t.ticket_id)
            feed.tickets.append(t)
        feed.tickets.sort(key=lambda t: (t.created_at, t.ticket_id))
    return feed


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for _, line in _jsonl(path)]
