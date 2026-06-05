"""Engine + session management for the local price-monitoring database.

The production URL is PostgreSQL (``postgresql+psycopg://...``); tests pass a
SQLite URL. Engines are cached per-URL so repeated calls are cheap.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from zokomart_hub.storage.tables import Base


@lru_cache
def get_engine(url: str) -> Engine:
    """Return a cached SQLAlchemy engine for ``url``.

    Intentionally cached for the process lifetime: the scheduler is a long-running
    service that reuses one pooled engine per URL across daily runs. There is no
    ``dispose()`` by design.
    """
    if not url:
        raise ValueError("database_url is empty; set DATABASE_URL in .env")
    return create_engine(url, future=True)


def init_db(url: str) -> None:
    """Create all tables if they do not exist."""
    Base.metadata.create_all(get_engine(url))


@contextmanager
def session_scope(url: str) -> Iterator[Session]:
    """Provide a transactional session scope; commit on success, rollback on error."""
    factory = sessionmaker(bind=get_engine(url), future=True)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
