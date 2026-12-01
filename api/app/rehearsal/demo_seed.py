"""`make demo` seeder (WS1): stores the approved demo ruleset RS-07-DEMO. Called by app.demo.run_seeders.

Runs after WS2's seeder (app.rules.demo_seed), which stores the circular CIRC-1405-07; if that seeder
is not built yet a placeholder document row is created (see store.py).
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app import models

from .ruleset_demo import demo_ruleset
from .store import PLACEHOLDER_TITLE


def seed(s: Session) -> str:
    rs = demo_ruleset()
    if s.get(models.RuleSet, rs.id) is not None:
        return f"{rs.id} already stored"
    placeholder = s.get(models.Document, rs.document_id) is None
    if placeholder:
        import hashlib

        s.add(models.Document(id=rs.document_id, title=PLACEHOLDER_TITLE.format(doc=rs.document_id),
                              sha256=hashlib.sha256(b"").hexdigest(), text=""))
        s.flush()
    s.add(models.RuleSet.from_schema(rs))
    s.flush()
    note = "; placeholder document (WS2 seeder not built)" if placeholder else ""
    return f"{rs.id}: {len(rs.rules)} approved rules, locked{note}"
