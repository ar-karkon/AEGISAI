"""Demo seeder (WS2): the sample circular CIRC-1405-07 as document + clauses. `seed(session) -> str`.

Called by `make demo` (app/demo.py, DEMO_SEEDERS) BEFORE WS1's ruleset seeder: rulesets.document_id
references documents.id. Nothing is written by hand here: the clause texts are the team's sample in
contracts/fixtures/document.json; the full text, offsets, sha256 and ambiguous terms are recomputed
from them with the same splitter and lexicon the upload route uses.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy.orm import Session

from .. import models
from ..rehearsal.extract import split_clauses

FIXTURE = Path(__file__).resolve().parents[3] / "contracts" / "fixtures" / "document.json"
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def sample_text() -> tuple[str, str, str]:
    """(document id, title, full text) of the sample circular."""
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))
    text = "\n".join(f"بند {c['no'].translate(_FA)}: {c['text']}" for c in fx["clauses"]) + "\n"
    return fx["id"], fx["title"], text


def seed(session: Session) -> str:
    doc_id, title, text = sample_text()
    clauses = split_clauses(text)
    old = session.get(models.Document, doc_id)
    if old is not None:
        session.delete(old)
        session.flush()
    session.add(models.Document(
        id=doc_id, title=title, sha256=hashlib.sha256(text.encode()).hexdigest(), text=text, uploaded_at=datetime.now(UTC),
        clauses=[models.Clause(no=c.no, text=c.text, start_offset=c.start_offset, end_offset=c.end_offset,
                               ambiguous_terms=list(c.ambiguous_terms)) for c in clauses],
    ))
    session.flush()
    unresolved = [c.no for c in clauses if c.ambiguous_terms]
    return f"{doc_id}: {len(clauses)} clauses ({', '.join(c.no for c in clauses)}), ambiguous: {', '.join(unresolved) or 'none'}"
