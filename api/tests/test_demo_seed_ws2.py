"""WS2 demo seeders on a real database (skipped without Postgres)."""

from __future__ import annotations

import json

from app.db import get_session
from app.memory import DbStore, demo_circular, demo_seed


def test_sample_circular_is_derived_from_the_fixture(pg):
    with get_session() as s:
        summary = demo_circular.seed(s)
    assert summary.startswith("CIRC-1405-07: 7 clauses (2, 3, 4, 5, 6, 7, 8)") and "ambiguous: 7" in summary
    doc = DbStore().get_document("CIRC-1405-07")
    fx = json.loads(demo_circular.FIXTURE.read_text(encoding="utf-8"))
    assert [(c.no, c.text) for c in doc.clauses] == [(c["no"], c["text"]) for c in fx["clauses"]]
    assert set(next(c for c in doc.clauses if c.no == "7").ambiguous_terms) >= {"مشترکان خاص", "پایان روز"}
    _, _, text = demo_circular.sample_text()
    for c in doc.clauses:
        assert text[c.start_offset:c.end_offset] == c.text
    with get_session() as s:  # idempotent: make demo can run twice
        demo_circular.seed(s)


def test_memory_starts_empty(pg):
    with get_session() as s:
        assert demo_seed.seed(s).startswith("incident tests in memory: 0")
