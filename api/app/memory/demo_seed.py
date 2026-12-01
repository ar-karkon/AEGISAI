"""Demo seeder (WS2): initial test memory. `seed(session) -> str`.

The demo starts with an EMPTY regression memory on purpose: the five-minute story is that the F2
incident becomes the first permanent test (PLAN «سناریوی دمو»). Pre-filling it would show a test
nobody derived from an incident in this run. This seeder only reports what memory holds.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import models


def seed(session: Session) -> str:
    n = session.scalar(select(func.count()).select_from(models.Test).where(models.Test.origin == "incident")) or 0
    return f"incident tests in memory: {n} (the demo starts empty by design)"
