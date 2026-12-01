"""Database access for every workstream. Owner: WS3.

    from app.db import get_session
    with get_session() as s:          # commits on success, rolls back on exception
        s.add(models.Alert(...))

In FastAPI routes use the dependency instead:  `s: Session = Depends(db_session)`.
The URL comes from DATABASE_URL (settings); tests call `configure(url)` to point at a test database.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from .settings import settings

_engine: Engine | None = None
_factory: sessionmaker[Session] | None = None


def configure(url: str | None = None) -> Engine:
    """(Re)create the engine. Called lazily with settings.database_url; tests pass their own URL."""
    global _engine, _factory
    if _engine is not None:
        _engine.dispose()
    _engine = create_engine(url or settings.database_url, pool_pre_ping=True, pool_size=5, max_overflow=5,
                            connect_args={"connect_timeout": 5})
    _factory = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def engine() -> Engine:
    if _engine is None:
        configure()
    assert _engine is not None
    return _engine


@contextmanager
def get_session() -> Iterator[Session]:
    engine()
    assert _factory is not None
    session = _factory()
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise
    finally:
        session.close()


def db_session() -> Iterator[Session]:
    """FastAPI dependency wrapping get_session()."""
    with get_session() as s:
        yield s


def ping() -> None:
    """Raises if the database is unreachable or not migrated."""
    with engine().connect() as c:
        c.execute(text("SELECT 1 FROM alembic_version"))
