"""Append-only audit log with a hash chain. Owner: WS3.

Every human approval, every agent tool call and every model call writes one entry:

    from app import audit
    audit.write(actor="human:sales_expert", action="incident.confirm", object_ref="INC-0142", detail={"rank": 1})
    audit.write(actor="model:qwen3-30b-a3b", action="llm.call", object_ref="investigate",
                tokens_in=15200, tokens_out=3200, cost_irr=86000)          # cost is computed by llm.py, in rials

Pass `session=` to make the entry part of your own transaction (it is then committed or rolled back
with your change); without it the entry is committed on its own.

hash = sha256(prev_hash + canonical JSON of the entry). The first entry's prev_hash is GENESIS.
Writers are serialized with a transaction-scoped advisory lock, so the chain never forks.
`verify()` recomputes the whole chain; the DB trigger from migration 0001 blocks UPDATE/DELETE.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from . import schemas
from .db import get_session
from .models import AuditEventRow

GENESIS = "0" * 64
_LOCK_KEY = 0x0AE9_15A0  # pg_advisory_xact_lock key for audit writers
_ACTOR = re.compile(r"^(human|model|system):[\w.\-/]+$")


def _canonical(e: dict[str, Any]) -> bytes:
    return json.dumps(e, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str).encode()


def _at_str(at: datetime) -> str:
    return at.astimezone(UTC).isoformat(timespec="microseconds")


def compute_hash(prev_hash: str, *, at: datetime, actor: str, action: str, object_ref: str, detail: dict[str, Any],
                 tokens_in: int, tokens_out: int, cost_irr: int) -> str:
    body = {"at": _at_str(at), "actor": actor, "action": action, "object_ref": object_ref, "detail": detail,
            "tokens_in": tokens_in, "tokens_out": tokens_out, "cost_irr": cost_irr}
    return hashlib.sha256(prev_hash.encode() + _canonical(body)).hexdigest()


def _row_hash(r: AuditEventRow, prev_hash: str) -> str:
    return compute_hash(prev_hash, at=r.at, actor=r.actor, action=r.action, object_ref=r.object_ref, detail=r.detail,
                        tokens_in=r.tokens_in, tokens_out=r.tokens_out, cost_irr=r.cost_irr)


def _append(s: Session, actor: str, action: str, object_ref: str, detail: dict[str, Any] | None,
            tokens_in: int, tokens_out: int, cost_irr: int, at: datetime | None) -> schemas.AuditEvent:
    if not _ACTOR.match(actor):
        raise ValueError(f"actor must be human:<role> | model:<name> | system:<module>, got {actor!r}")
    for name, v in (("tokens_in", tokens_in), ("tokens_out", tokens_out), ("cost_irr", cost_irr)):
        if not isinstance(v, int) or isinstance(v, bool) or v < 0:
            raise ValueError(f"{name} must be a non-negative int (cost in rials), got {v!r}")
    if at is not None and at.tzinfo is None:
        raise ValueError("at must be timezone-aware (UTC)")
    at = (at or datetime.now(UTC)).astimezone(UTC)
    # what JSONB will give back on read: plain JSON types only
    detail = json.loads(json.dumps(detail or {}, ensure_ascii=False, default=str))

    s.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": _LOCK_KEY})
    prev = s.scalar(select(AuditEventRow.hash).order_by(AuditEventRow.seq.desc()).limit(1)) or GENESIS
    h = compute_hash(prev, at=at, actor=actor, action=action, object_ref=object_ref, detail=detail,
                     tokens_in=tokens_in, tokens_out=tokens_out, cost_irr=cost_irr)
    row = AuditEventRow(at=at, actor=actor, action=action, object_ref=object_ref, detail=detail, tokens_in=tokens_in,
                        tokens_out=tokens_out, cost_irr=cost_irr, prev_hash=prev, hash=h)
    s.add(row)
    s.flush()
    return row.to_schema()


def write(actor: str, action: str, object_ref: str, detail: dict[str, Any] | None = None, *, tokens_in: int = 0,
          tokens_out: int = 0, cost_irr: int = 0, at: datetime | None = None, session: Session | None = None) -> schemas.AuditEvent:
    """Append one entry. actor: "human:<role>" | "model:<name>" | "system:<module>"; action e.g. "ruleset.lock"."""
    if session is not None:
        return _append(session, actor, action, object_ref, detail, tokens_in, tokens_out, cost_irr, at)
    with get_session() as s:
        return _append(s, actor, action, object_ref, detail, tokens_in, tokens_out, cost_irr, at)


def recent(limit: int = 100, action: str | None = None, object_ref: str | None = None,
           session: Session | None = None) -> list[schemas.AuditEvent]:
    """Newest first."""
    q = select(AuditEventRow).order_by(AuditEventRow.seq.desc()).limit(min(max(limit, 1), 1000))
    if action:
        q = q.where(AuditEventRow.action == action)
    if object_ref:
        q = q.where(AuditEventRow.object_ref == object_ref)
    if session is not None:
        return [r.to_schema() for r in session.scalars(q)]
    with get_session() as s:
        return [r.to_schema() for r in s.scalars(q)]


@dataclass
class ChainReport:
    ok: bool
    entries: int
    first_bad_seq: int | None = None
    reason: str = ""


def verify(session: Session | None = None) -> ChainReport:
    """Recompute every hash in order. Detects edits, deletions in the middle, and reordering."""
    def run(s: Session) -> ChainReport:
        prev, n = GENESIS, 0
        for r in s.scalars(select(AuditEventRow).order_by(AuditEventRow.seq).execution_options(yield_per=1000)):
            n += 1
            if r.prev_hash != prev:
                return ChainReport(False, n, r.seq, "prev_hash با ردیف قبلی نمی‌خواند (حذف یا جابه‌جایی)")
            if _row_hash(r, prev) != r.hash:
                return ChainReport(False, n, r.seq, "محتوای ردیف با هش آن نمی‌خواند (ویرایش)")
            prev = r.hash
        return ChainReport(True, n)

    if session is not None:
        return run(session)
    with get_session() as s:
        return run(s)
