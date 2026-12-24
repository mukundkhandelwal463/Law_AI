"""Phase 13 tests: offline Windows 11 mode, persistent vectors & signed package import."""

import base64
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.api.v1.health import collect_readiness_checks
from app.auth.email_service import DevOutboxEmailAdapter
from app.core.config import get_settings
from app.ingestion.models import (
    AuthorityLevel,
    Document,
    DocumentStatus,
    DocumentType,
    Source,
    SourceKind,
)
from app.ingestion.service import get_object_storage
from app.rag.models import Chunk, IndexStatus
from app.rag.vector_store import InMemoryVectorStore
from app.updates.packages import build_signed_knowledge_package
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session
from tests.test_retrieval_benchmark import _login_admin, _signup_verify_and_login_user


@pytest.mark.asyncio
async def test_persistent_local_vector_store_survives_restart(tmp_path: Path) -> None:
    """Offline vector store writes JSON to disk and reloads vectors after process restart."""
    vec_file = tmp_path / "offline" / "vectors.json"
    store1 = InMemoryVectorStore(persist_path=vec_file)
    await store1.upsert_vectors(
        "bharatlaw_chunks",
        ["chunk-1"],
        [[1.0, 0.0, 0.0]],
        [{"document_id": "doc-1", "index_status": "indexed", "authority_level": "primary"}],
    )
    assert vec_file.exists()

    # Simulate restart with fresh store object reading same file
    store2 = InMemoryVectorStore(persist_path=vec_file)
    hits = await store2.search_vectors("bharatlaw_chunks", [1.0, 0.0, 0.0], limit=5)
    assert len(hits) == 1
    assert hits[0]["chunk_id"] == "chunk-1"


def test_offline_mode_status_and_readiness_without_docker(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """APP_MODE=offline reports edition=offline, ready=200 & Tauri scaffold without Redis/Qdrant."""
    base_settings = get_settings()
    offline_settings = base_settings.model_copy(
        update={
            "APP_MODE": "offline",
            "OBJECT_STORAGE_BACKEND": "local",
            "OFFLINE_DATA_DIR": str(tmp_path / "offline_data"),
        }
    )
    client.app.dependency_overrides[get_settings] = lambda: offline_settings  # type: ignore[attr-defined]
    client.app.dependency_overrides.pop(collect_readiness_checks, None)  # type: ignore[attr-defined]

    try:
        ready_resp = client.get("/api/v1/ready")
        assert ready_resp.status_code == 200
        assert ready_resp.json()["status"] == "ready"
        assert ready_resp.json()["checks"]["redis"]["backend"] == "local-in-process"
        assert ready_resp.json()["checks"]["qdrant"]["backend"] == "local-persistent-json"

        sys_resp = client.get("/api/v1/system/status")
        assert sys_resp.status_code == 200
        assert sys_resp.json()["edition"] == "offline"
        assert any(
            m["key"] == "offline_windows" and m["status"] == "active"
            for m in sys_resp.json()["modules"]
        )

        off_resp = client.get("/api/v1/offline/status")
        assert off_resp.status_code == 200
        odata = off_resp.json()
        assert odata["app_mode"] == "offline"
        assert odata["offline_ready"] is True
        assert odata["tauri_scaffold_present"] is True
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_offline_signed_package_import_roundtrip_and_tamper_rejection(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Offline importer accepts valid Ed25519 package and rejects tampered bundles/non-admins."""
    seed_b64 = base64.b64encode(bytes(range(32))).decode("ascii")
    base_settings = get_settings()
    signing_settings = base_settings.model_copy(
        update={"PACKAGE_SIGNING_PRIVATE_KEY_B64": seed_b64}
    )
    client.app.dependency_overrides[get_settings] = lambda: signing_settings  # type: ignore[attr-defined]

    try:
        admin_headers = _login_admin(client, test_db_session)
        src = Source(
            name="Online Source Export",
            source_kind=SourceKind.OFFICIAL.value,
            base_url="https://legislative.gov.in",
            licence="Official Public Text",
            requires_permission_record=False,
            is_active=True,
        )
        test_db_session.add(src)
        test_db_session.flush()
        now_ts = datetime.now(UTC)
        storage = client.app.dependency_overrides[get_object_storage]()  # type: ignore[attr-defined]
        doc_bytes = b"Article 19 guarantees freedom of speech and expression."
        storage.put_bytes("official/art19.txt", doc_bytes, "text/plain")
        doc = Document(
            source_id=src.id,
            doc_type=DocumentType.CONSTITUTION.value,
            authority_level=AuthorityLevel.PRIMARY.value,
            title="Article 19 Official Text",
            language="en",
            original_filename="art19.txt",
            mime_type="text/plain",
            file_size_bytes=len(doc_bytes),
            file_key="official/art19.txt",
            sha256="c" * 64,
            retrieved_at=now_ts,
            published_at=now_ts,
            status=DocumentStatus.PUBLISHED.value,
            extracted_text=doc_bytes.decode("utf-8"),
        )
        test_db_session.add(doc)
        test_db_session.flush()
        test_db_session.add(
            Chunk(
                document_id=doc.id,
                ordinal=0,
                source_type="constitution",
                authority_level="primary",
                heading_path="Constitution > Article 19",
                text=doc_bytes.decode("utf-8"),
                token_count=9,
                embedding_model="local-hashed-bge-fallback-256d",
                index_status=IndexStatus.INDEXED.value,
            )
        )
        test_db_session.commit()

        pkg = build_signed_knowledge_package(
            test_db_session,
            version="1.0.0",
            edition_compatibility="online-v1/windows-offline-v1",
            storage=storage,
            settings=signing_settings,
        )
        bundle_bytes = storage.get_bytes(pkg.bundle_file_key)

        # Simulate fresh offline machine DB (wipe original doc & chunk)
        test_db_session.execute(delete(Chunk))
        test_db_session.execute(delete(Document))
        test_db_session.commit()

        # Tampered bundle MUST be rejected with 400 and import zero rows
        tampered = bytearray(bundle_bytes)
        tampered[-1] ^= 0xAA
        bad_resp = client.post(
            "/api/v1/offline/packages/import",
            files={"file": ("bad.zip", bytes(tampered), "application/zip")},
            data={
                "expected_bundle_sha256": pkg.bundle_sha256,
                "expected_public_key_b64": pkg.public_key_b64,
            },
            headers=admin_headers,
        )
        assert bad_resp.status_code == 400
        assert test_db_session.execute(select(Document)).first() is None

        # Valid signed package imports cleanly & deduplicates on rerun
        ok1 = client.post(
            "/api/v1/offline/packages/import",
            files={"file": ("ok.zip", bundle_bytes, "application/zip")},
            data={
                "expected_bundle_sha256": pkg.bundle_sha256,
                "expected_public_key_b64": pkg.public_key_b64,
            },
            headers=admin_headers,
        )
        assert ok1.status_code == 201, ok1.text
        assert ok1.json()["imported_documents"] == 1
        assert ok1.json()["imported_chunks"] == 1

        ok2 = client.post(
            "/api/v1/offline/packages/import",
            files={"file": ("ok.zip", bundle_bytes, "application/zip")},
            data={
                "expected_bundle_sha256": pkg.bundle_sha256,
                "expected_public_key_b64": pkg.public_key_b64,
            },
            headers=admin_headers,
        )
        assert ok2.status_code == 201
        assert ok2.json()["imported_documents"] == 0
        assert ok2.json()["skipped_documents"] == 1

        # Non-admin blocked with 403
        client.cookies.clear()
        u_headers = _signup_verify_and_login_user(
            client, dev_email_outbox, email="offline.citizen@example.org"
        )
        assert (
            client.post(
                "/api/v1/offline/packages/import",
                files={"file": ("ok.zip", bundle_bytes, "application/zip")},
                data={
                    "expected_bundle_sha256": pkg.bundle_sha256,
                    "expected_public_key_b64": pkg.public_key_b64,
                },
                headers=u_headers,
            ).status_code
            == 403
        )
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_offline_signup_auto_activates_local_account(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """Offline desktop users have no SMTP server, so local signups activate immediately."""
    base_settings = get_settings()
    offline_settings = base_settings.model_copy(
        update={
            "APP_MODE": "offline",
            "OBJECT_STORAGE_BACKEND": "local",
            "OFFLINE_DATA_DIR": str(tmp_path / "offline_signup"),
        }
    )
    client.app.dependency_overrides[get_settings] = lambda: offline_settings  # type: ignore[attr-defined]
    try:
        signup_resp = client.post(
            "/api/v1/auth/signup",
            json={
                "email": "local.advocate@example.org",
                "full_name": "Local Offline Advocate",
                "password": "StrongLocalPassword!1",
                "role": "user",
                "accepted_online_notice": True,
            },
        )
        assert signup_resp.status_code == 201, signup_resp.text
        sdata = signup_resp.json()
        assert sdata["email_verification_sent"] is False
        assert sdata["delivery_mode"] == "local_offline"
        assert sdata["user"]["status"] == "active"

        login_resp = client.post(
            "/api/v1/auth/login",
            json={
                "email": "local.advocate@example.org",
                "password": "StrongLocalPassword!1",
            },
        )
        assert login_resp.status_code == 200, login_resp.text
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]
