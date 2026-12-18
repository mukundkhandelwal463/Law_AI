"""Database engine, session factory, and connectivity health check."""

from collections.abc import Generator
from functools import lru_cache
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.adapters import AdapterHealth
from app.core.config import get_settings


def _build_engine(database_url: str) -> Engine:
    connect_args: dict[str, Any] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(
        database_url,
        pool_pre_ping=True,
        connect_args=connect_args,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return cached SQLAlchemy engine configured from environment."""
    settings = get_settings()
    return _build_engine(settings.DATABASE_URL)


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Return cached SQLAlchemy session factory."""
    return sessionmaker(
        bind=get_engine(),
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )


def get_db() -> Generator[Session, None, None]:
    """Yield a managed database session per request."""
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


def check_database_health(engine: Engine | None = None) -> AdapterHealth:
    """Execute SELECT 1 against the configured relational database."""
    target_engine = engine or get_engine()
    backend_name = target_engine.dialect.name
    try:
        with target_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return AdapterHealth(
            status="ok",
            backend=backend_name,
            detail="Database connection verified",
        )
    except SQLAlchemyError as exc:
        return AdapterHealth(
            status="unavailable",
            backend=backend_name,
            detail=f"Database unreachable ({type(exc).__name__})",
        )
