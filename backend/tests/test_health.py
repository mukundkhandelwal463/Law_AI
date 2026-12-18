"""Phase 0 verification tests: health, readiness, errors, logging, adapters, migrations."""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from app.api.v1.health import collect_readiness_checks
from app.core.adapters import AdapterHealth, LocalFilesystemObjectStorage
from app.core.config import Settings
from app.core.logging import REDACTED_VALUE, redact_value
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect


def test_health_endpoint(client: TestClient) -> None:
    """Liveness check returns 200 OK with application metadata and request ID."""
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert "X-Request-ID" in response.headers
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app"] == "BharatLaw AI"
    assert payload["version"] == "0.1.0"


def test_readiness_healthy_and_degraded(client: TestClient) -> None:
    """Readiness returns 200 when all checks pass and 503 when any dependency degrades."""
    ok_resp = client.get("/api/v1/ready")
    assert ok_resp.status_code == 200
    assert ok_resp.json()["status"] == "ready"

    async def degraded_checks() -> dict[str, AdapterHealth]:
        return {
            "database": AdapterHealth(status="ok", backend="postgres", detail="ok"),
            "redis": AdapterHealth(status="unavailable", backend="redis", detail="down"),
            "qdrant": AdapterHealth(status="ok", backend="qdrant", detail="ok"),
            "storage": AdapterHealth(status="ok", backend="s3", detail="ok"),
        }

    app = client.app
    app.dependency_overrides[collect_readiness_checks] = degraded_checks  # type: ignore[attr-defined]
    degraded_resp = client.get("/api/v1/ready")
    assert degraded_resp.status_code == 503
    body = degraded_resp.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"]["status"] == "unavailable"


def test_system_status_exposes_honest_counts_and_disclosures(client: TestClient) -> None:
    """System status reports database-backed zero counts and required legal notices."""
    response = client.get("/api/v1/system/status")
    assert response.status_code == 200
    data = response.json()
    assert data["edition"] == "online"
    assert data["offline_ready_architecture"] is True
    assert data["corpus_counts"] == {
        "constitution_articles": 0,
        "legislation_acts": 0,
        "judgments": 0,
        "books": 0,
    }
    assert any(m["key"] == "foundation" and m["status"] == "active" for m in data["modules"])
    assert len(data["disclosures"]) >= 3


def test_uniform_error_envelope(client: TestClient) -> None:
    """Unknown API routes return uniform {code, message, request_id} error JSON."""
    response = client.get("/api/v1/nonexistent-route", headers={"X-Request-ID": "req-123"})
    assert response.status_code == 404
    assert response.headers["X-Request-ID"] == "req-123"
    body = response.json()
    assert set(body.keys()) == {"code", "message", "request_id"}
    assert body["code"] == "http_404"
    assert body["request_id"] == "req-123"


def test_log_redaction_strips_secrets_and_legal_text() -> None:
    """Sensitive credentials, prompts, and case text are never written raw into logs."""
    raw = {
        "request_id": "abc",
        "password": "my-secret-password",
        "nested": {
            "prompt": "Confidential client narrative",
            "document_text": "FIR details",
            "safe_field": "kept",
        },
    }
    cleaned = redact_value(raw)
    assert cleaned["request_id"] == "abc"
    assert cleaned["password"] == REDACTED_VALUE
    assert cleaned["nested"]["prompt"] == REDACTED_VALUE
    assert cleaned["nested"]["document_text"] == REDACTED_VALUE
    assert cleaned["nested"]["safe_field"] == "kept"


def test_production_secret_validation() -> None:
    """Production settings reject default or short secret keys."""
    with pytest.raises(ValueError):
        Settings(APP_ENV="production", SECRET_KEY="dev-only-change-this-secret-key-min-32-chars")


def test_local_object_storage_blocks_path_traversal(tmp_path: Path) -> None:
    """Local storage adapter persists valid keys and blocks path traversal attempts."""
    storage = LocalFilesystemObjectStorage(tmp_path / "store")
    assert storage.health_check().status == "ok"
    storage.put_bytes("legal/sample.txt", b"constitution", "text/plain")
    assert storage.get_bytes("legal/sample.txt") == b"constitution"

    with pytest.raises(ValueError):
        storage.put_bytes("../escape.txt", b"bad", "text/plain")
    with pytest.raises(ValueError):
        storage.get_bytes("/abs/path.txt")

    storage.delete_object("legal/sample.txt")
    assert not (tmp_path / "store" / "legal" / "sample.txt").exists()


def test_alembic_upgrade_and_downgrade_roundtrip(tmp_path: Path) -> None:
    """Alembic baseline migration applies and downgrades cleanly from a fresh database."""
    backend_dir = Path(__file__).resolve().parents[1]
    db_path = tmp_path / "migration_roundtrip.db"
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", f"sqlite+pysqlite:///{db_path}")

    command.upgrade(alembic_cfg, "head")
    engine = create_engine(f"sqlite+pysqlite:///{db_path}")
    tables = set(inspect(engine).get_table_names())
    assert {
        "system_metadata",
        "users",
        "sessions",
        "auth_tokens",
        "audit_logs",
        "sources",
        "documents",
        "ingestion_jobs",
        "reviews",
        "acts",
        "provisions",
        "provision_versions",
        "amendments",
        "notifications",
        "courts",
        "judgments",
        "judgment_paragraphs",
        "citations",
        "treatments",
        "import_checkpoints",
        "chunks",
        "chat_sessions",
        "chat_messages",
        "books",
        "book_editions",
        "book_licences",
        "book_chapters",
        "academic_publications",
        "cases",
        "case_parties",
        "case_documents",
        "case_facts",
        "case_issues",
        "case_events",
        "case_evidence",
        "analyses",
        "similar_case_results",
        "case_strategies",
        "case_exposure_assessments",
        "case_reports",
        "model_catalogue",
        "update_runs",
        "data_packages",
    }.issubset(tables)

    command.downgrade(alembic_cfg, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()
