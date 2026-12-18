"""Shared Pytest fixtures for BharatLaw AI backend tests."""

from collections.abc import Generator
from pathlib import Path

import pytest
from app.api.v1.health import collect_readiness_checks
from app.core.adapters import AdapterHealth
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker


@pytest.fixture()
def test_db_session(tmp_path: Path) -> Generator[Session, None, None]:
    """Provide an isolated SQLite database session per test."""
    db_file = tmp_path / "test_bharatlaw.db"
    engine = create_engine(
        f"sqlite+pysqlite:///{db_file}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    session = testing_session_local()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def client(test_db_session: Session) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to an isolated test database."""
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield test_db_session

    async def override_readiness() -> dict[str, AdapterHealth]:
        return {
            "database": AdapterHealth(status="ok", backend="sqlite", detail="Test DB ok"),
            "redis": AdapterHealth(status="ok", backend="redis", detail="Test Redis ok"),
            "qdrant": AdapterHealth(status="ok", backend="qdrant", detail="Test Qdrant ok"),
            "storage": AdapterHealth(status="ok", backend="local", detail="Test Storage ok"),
        }

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[collect_readiness_checks] = override_readiness

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()
