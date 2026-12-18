"""Shared Pytest fixtures for BharatLaw AI backend tests."""

from collections.abc import Generator
from pathlib import Path

import app.assistant.models  # noqa: F401
import app.auth.models  # noqa: F401
import app.books.models  # noqa: F401
import app.case_intelligence.models  # noqa: F401
import app.cases.models  # noqa: F401
import app.ingestion.models  # noqa: F401
import app.judgments.models  # noqa: F401
import app.legal.models  # noqa: F401
import app.rag.models  # noqa: F401
import app.reports.models  # noqa: F401
import app.updates.models  # noqa: F401
import pytest
from app.api.v1.assistant import get_llm_provider_dep
from app.api.v1.health import collect_readiness_checks
from app.assistant.llm import LocalGroundedSynthesisLLMProvider
from app.auth.email_service import DevOutboxEmailAdapter, EmailAdapter, get_email_adapter
from app.auth.rate_limit import RateLimiter, get_rate_limiter
from app.core.adapters import (
    AdapterHealth,
    LLMProvider,
    LocalFilesystemObjectStorage,
    ObjectStorage,
)
from app.db.base import Base
from app.db.session import get_db
from app.ingestion.service import get_object_storage
from app.main import create_app
from app.rag.vector_store import _LOCAL_VECTOR_STORE_SINGLETON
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
def dev_email_outbox() -> DevOutboxEmailAdapter:
    """In-memory email outbox adapter for inspecting verification/reset emails in tests."""
    return DevOutboxEmailAdapter(write_to_disk=False)


@pytest.fixture()
def test_rate_limiter() -> RateLimiter:
    """Isolated in-memory rate limiter per test."""
    return RateLimiter(redis_url="memory://", max_requests=25, window_seconds=60)


@pytest.fixture()
def client(
    tmp_path: Path,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
    test_rate_limiter: RateLimiter,
) -> Generator[TestClient, None, None]:
    """FastAPI TestClient wired to isolated DB, local storage, email outbox, and limiter."""
    app = create_app()
    storage = LocalFilesystemObjectStorage(tmp_path / "object_store")

    def override_get_db() -> Generator[Session, None, None]:
        yield test_db_session

    def override_email_adapter() -> EmailAdapter:
        return dev_email_outbox

    def override_rate_limiter() -> RateLimiter:
        return test_rate_limiter

    def override_storage() -> ObjectStorage:
        return storage

    def override_llm() -> LLMProvider:
        return LocalGroundedSynthesisLLMProvider()

    async def override_readiness() -> dict[str, AdapterHealth]:
        return {
            "database": AdapterHealth(status="ok", backend="sqlite", detail="Test DB ok"),
            "redis": AdapterHealth(status="ok", backend="redis", detail="Test Redis ok"),
            "qdrant": AdapterHealth(status="ok", backend="qdrant", detail="Test Qdrant ok"),
            "storage": AdapterHealth(status="ok", backend="local", detail="Test Storage ok"),
        }

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_email_adapter] = override_email_adapter
    app.dependency_overrides[get_rate_limiter] = override_rate_limiter
    app.dependency_overrides[get_object_storage] = override_storage
    app.dependency_overrides[get_llm_provider_dep] = override_llm
    app.dependency_overrides[collect_readiness_checks] = override_readiness

    _LOCAL_VECTOR_STORE_SINGLETON.clear()
    with TestClient(app) as test_client:
        yield test_client

    _LOCAL_VECTOR_STORE_SINGLETON.clear()
    app.dependency_overrides.clear()
