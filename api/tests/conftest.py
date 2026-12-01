"""Shared fixtures. `pg`: a real, migrated Postgres (owner WS3).

Uses AEGIS_TEST_DATABASE_URL (default: local aegis_test database); tests that need it are skipped
when no database answers, so `make test` still runs on a laptop without Postgres. CI provides one.
The database is wiped: never point this at a database you care about.
"""

from __future__ import annotations

import os

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

TEST_DB_URL = os.environ.get("AEGIS_TEST_DATABASE_URL", "postgresql+psycopg://aegis:aegis@localhost:5432/aegis_test")
API_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _reachable(url: str) -> str | None:
    try:
        with create_engine(url, connect_args={"connect_timeout": 2}).connect() as c:
            c.execute(text("SELECT 1"))
        return None
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}"


@pytest.fixture(scope="session")
def _migrated_db():
    why = _reachable(TEST_DB_URL)
    if why:
        pytest.skip(f"no test Postgres at AEGIS_TEST_DATABASE_URL ({why})")
    eng = create_engine(TEST_DB_URL)
    with eng.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    cfg = Config(os.path.join(API_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(API_DIR, "migrations"))
    cfg.attributes["url"] = TEST_DB_URL
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    eng.dispose()
    return cfg


@pytest.fixture
def pg(_migrated_db):
    """Empty, migrated database; app.db points at it for the test."""
    from app import db
    from app.models import Base

    eng = db.configure(TEST_DB_URL)
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with eng.begin() as c:
        c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    yield eng
    db.configure(TEST_DB_URL)  # drop any connections left open by the test
