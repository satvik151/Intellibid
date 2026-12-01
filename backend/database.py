"""SQLAlchemy database engine, session management, and initialization helpers."""

from __future__ import annotations

from collections.abc import Generator
from typing import Any

from fastapi import Request
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base class for IntelliBid SQLAlchemy models."""


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy Engine for PostgreSQL or test databases."""
    url = database_url or get_settings().database_url
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Create a bound SQLAlchemy session factory."""
    return sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Non-destructively create missing database tables without dropping existing data."""
    import backend.models  # noqa: F401

    Base.metadata.create_all(bind=engine, checkfirst=True)


def check_db_connection(engine: Engine) -> bool:
    """Return True if a lightweight SELECT 1 query succeeds against the database."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return True
    except Exception:
        return False


def get_db(request: Request) -> Generator[Session, None, None]:
    """Yield a managed SQLAlchemy session, reusing app.state.session_factory when available."""
    session_factory = getattr(request.app.state, "session_factory", None)
    if session_factory is not None:
        session = session_factory()
        try:
            yield session
        finally:
            session.close()
        return

    engine = create_db_engine()
    local_factory = create_session_factory(engine)
    session = local_factory()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
