"""Phase 12 tests: staged source polling, SSRF guards, Ed25519 signed packages & RBAC."""

import base64
import io
import uuid
import zipfile
from datetime import UTC, datetime

import pytest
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
from app.updates import service as updates_service
from app.updates.models import DataPackage, PackageStatus
from app.updates.monitor import validate_official_https_url
from app.updates.packages import verify_signed_package_bytes
from app.workers.celery_app import celery_app
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker
from tests.test_retrieval_benchmark import _login_admin, _signup_verify_and_login_user


def _seed_official_source(db: Session, name: str = "Official Gazette Test") -> Source:
    src = Source(
        name=name,
        source_kind=SourceKind.OFFICIAL.value,
        base_url="https://egazette.gov.in/manifest.json",
        licence="Government Official Publication",
        requires_permission_record=False,
        is_active=True,
    )
    db.add(src)
    db.commit()
    db.refresh(src)
    return src


def test_approved_source_poll_stages_in_review_deduplicates_and_blocks_ssrf(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Discovered items ALWAYS land in in_review (never auto-published) & SSRF URLs blocked."""
    for bad_url in (
        "http://egazette.gov.in/feed.json",
        "https://localhost/feed.json",
        "https://127.0.0.1/feed.json",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.5/internal.json",
    ):
        with pytest.raises(ValueError):
            validate_official_https_url(bad_url)

    admin_headers = _login_admin(client, test_db_session)
    src = _seed_official_source(test_db_session)

    items = [
        {
            "title": "New Gazette Notification 2026 (Staged)",
            "doc_type": "notification",
            "source_url": "https://egazette.gov.in/notif-2026.txt",
            "filename": "notif_2026.txt",
            "mime_type": "text/plain",
            "content_text": "StagedNotificationTerm998 official commencement notification text.",
            "language": "en",
        },
        {
            "title": "Amendment Bill Extract (Staged)",
            "doc_type": "legislation",
            "source_url": "https://egazette.gov.in/amend-2026.txt",
            "filename": "amend_2026.txt",
            "mime_type": "text/plain",
            "content_text": "Proposed statutory update awaiting admin approval.",
            "language": "en",
        },
    ]
    poll1 = client.post(
        "/api/v1/admin/updates/poll",
        json={"source_id": str(src.id), "staged_items": items},
        headers=admin_headers,
    )
    assert poll1.status_code == 201, poll1.text
    r1 = poll1.json()
    assert r1["discovered_count"] == 2
    assert r1["staged_count"] == 2
    assert r1["skipped_count"] == 0
    assert r1["failed_count"] == 0

    staged_docs = (
        test_db_session.execute(select(Document).where(Document.source_id == src.id))
        .scalars()
        .all()
    )
    assert len(staged_docs) == 2
    assert all(d.status == DocumentStatus.IN_REVIEW.value for d in staged_docs)

    # Unapproved staged docs must NOT appear in public hybrid search
    search_resp = client.post("/api/v1/legal/search", json={"query": "StagedNotificationTerm998"})
    assert search_resp.status_code == 200
    assert search_resp.json()["hits"] == []

    # Re-polling exact same items deduplicates cleanly via SHA-256
    poll2 = client.post(
        "/api/v1/admin/updates/poll",
        json={"source_id": str(src.id), "staged_items": items},
        headers=admin_headers,
    )
    assert poll2.status_code == 201
    r2 = poll2.json()
    assert r2["staged_count"] == 0
    assert r2["skipped_count"] == 2

    runs_resp = client.get("/api/v1/admin/updates/runs")
    assert runs_resp.status_code == 200
    assert len(runs_resp.json()) == 2


def test_signed_package_build_verify_tamper_detection_and_isolation(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Packages bundle ONLY approved corpus (zero private/draft data) with Ed25519 signature."""
    seed_b64 = base64.b64encode(bytes(range(32))).decode("ascii")
    base_settings = get_settings()
    signing_settings = base_settings.model_copy(
        update={"PACKAGE_SIGNING_PRIVATE_KEY_B64": seed_b64}
    )
    client.app.dependency_overrides[get_settings] = lambda: signing_settings  # type: ignore[attr-defined]

    try:
        admin_headers = _login_admin(client, test_db_session)
        src = _seed_official_source(test_db_session, name="Signed Package Source")
        storage = client.app.dependency_overrides[get_object_storage]()  # type: ignore[attr-defined]
        now_ts = datetime.now(UTC)

        # 1. Published doc + chunk (MUST be included)
        pub_bytes = b"Article 21 Official Text: Protection of life and personal liberty."
        pub_key = "official/art21_pkg.txt"
        storage.put_bytes(pub_key, pub_bytes, "text/plain")
        pub_doc = Document(
            source_id=src.id,
            doc_type=DocumentType.CONSTITUTION.value,
            authority_level=AuthorityLevel.PRIMARY.value,
            title="Article 21 Official Text",
            language="en",
            original_filename="art21.txt",
            mime_type="text/plain",
            file_size_bytes=len(pub_bytes),
            file_key=pub_key,
            sha256="a" * 64,
            retrieved_at=now_ts,
            published_at=now_ts,
            status=DocumentStatus.PUBLISHED.value,
            extracted_text=pub_bytes.decode("utf-8"),
        )
        # 2. Unapproved in_review doc (MUST NOT be included)
        draft_doc = Document(
            source_id=src.id,
            doc_type=DocumentType.NOTIFICATION.value,
            authority_level=AuthorityLevel.PRIMARY.value,
            title="UNAPPROVED_SECRET_DRAFT_777",
            language="en",
            original_filename="draft.txt",
            mime_type="text/plain",
            file_size_bytes=30,
            file_key="staging/draft.txt",
            sha256="b" * 64,
            retrieved_at=now_ts,
            status=DocumentStatus.IN_REVIEW.value,
            extracted_text="UNAPPROVED_SECRET_DRAFT_777",
        )
        test_db_session.add_all([pub_doc, draft_doc])
        test_db_session.flush()
        test_db_session.add(
            Chunk(
                document_id=pub_doc.id,
                ordinal=0,
                source_type="constitution",
                authority_level="primary",
                heading_path="Constitution > Article 21",
                text=pub_bytes.decode("utf-8"),
                token_count=12,
                embedding_model="local-hashed-bge-fallback-256d",
                index_status=IndexStatus.INDEXED.value,
            )
        )
        test_db_session.commit()

        # Register pinned offline model
        model_resp = client.post(
            "/api/v1/admin/models",
            json={
                "name": "Qwen2.5-7B-Instruct-Offline",
                "role": "llm_qa",
                "provider": "llama_cpp",
                "model_format": "gguf",
                "version_tag": "q4_k_m",
                "licence": "Apache-2.0",
                "offline_compatible": True,
                "supports_hindi": True,
            },
            headers=admin_headers,
        )
        assert model_resp.status_code == 201

        # Create private user case doc (MUST NOT leak into signed public knowledge package)
        client.cookies.clear()
        u_headers = _signup_verify_and_login_user(
            client, dev_email_outbox, email="pkg.private@example.org"
        )
        c_resp = client.post(
            "/api/v1/cases",
            json={"title": "Private Matter", "category": "civil", "user_role": "plaintiff"},
            headers=u_headers,
        )
        case_id = c_resp.json()["case"]["id"]
        client.post(
            f"/api/v1/cases/{case_id}/documents",
            files={"file": ("secret.txt", b"PRIVATE_CLIENT_SECRET_888", "text/plain")},
            data={"case_doc_type": "contract", "title": "PRIVATE_CLIENT_SECRET_888"},
            headers=u_headers,
        )

        # Log back in as admin to build & sign package
        client.cookies.clear()
        admin_headers = _login_admin(client, test_db_session)
        build_resp = client.post(
            "/api/v1/admin/packages/build",
            json={"version": "1.0.0"},
            headers=admin_headers,
        )
        assert build_resp.status_code == 201, build_resp.text
        pkg = build_resp.json()
        pkg_db_id = pkg["id"]
        assert pkg["document_count"] == 1
        assert pkg["chunk_count"] == 1
        assert pkg["signature_algorithm"] == "ed25519"
        assert "private_key" not in build_resp.text

        # Public listing + download + verify
        pub_list = client.get("/api/v1/updates/packages")
        assert pub_list.status_code == 200
        assert len(pub_list.json()) == 1

        dl = client.get(f"/api/v1/updates/packages/{pkg_db_id}/download")
        assert dl.status_code == 200
        assert dl.headers["content-type"] == "application/zip"
        assert dl.headers["x-package-sha256"] == pkg["bundle_sha256"]

        with zipfile.ZipFile(io.BytesIO(dl.content), mode="r") as zf:
            all_text = "\n".join(
                zf.read(name).decode("utf-8", errors="ignore") for name in zf.namelist()
            )
            assert "Article 21 Official Text" in all_text
            assert "Qwen2.5-7B-Instruct-Offline" in all_text
            assert "UNAPPROVED_SECRET_DRAFT_777" not in all_text
            assert "PRIVATE_CLIENT_SECRET_888" not in all_text

        ver_ok = client.post(f"/api/v1/updates/packages/{pkg_db_id}/verify")
        assert ver_ok.status_code == 200
        vdata = ver_ok.json()
        assert vdata["valid"] is True
        assert vdata["signature_valid"] is True
        assert vdata["manifest_hash_valid"] is True
        assert vdata["bundle_hash_valid"] is True
        assert vdata["chunks_hash_valid"] is True
        assert vdata["verified_documents"] == 1

        # Wrong public key MUST fail signature verification
        bad_key_b64 = base64.b64encode(b"\x01" * 32).decode("ascii")
        bad_sig = verify_signed_package_bytes(
            dl.content,
            expected_bundle_sha256=pkg["bundle_sha256"],
            expected_public_key_b64=bad_key_b64,
        )
        assert bad_sig.valid is False
        assert bad_sig.signature_valid is False

        # Tampering 1 byte in stored ZIP MUST fail live verification
        pkg_row = test_db_session.get(DataPackage, uuid.UUID(pkg_db_id))
        assert pkg_row is not None
        tampered = bytearray(dl.content)
        tampered[-1] ^= 0xFF
        storage.put_bytes(pkg_row.bundle_file_key, bytes(tampered), "application/zip")
        ver_bad = client.post(f"/api/v1/updates/packages/{pkg_db_id}/verify")
        assert ver_bad.status_code == 200
        assert ver_bad.json()["valid"] is False
        assert ver_bad.json()["bundle_hash_valid"] is False

        # Revoke package -> removed from public list and download returns 410
        rev_resp = client.post(
            f"/api/v1/admin/packages/{pkg_db_id}/revoke",
            json={"reason": "Tampered drill verification"},
            headers=admin_headers,
        )
        assert rev_resp.status_code == 200
        assert rev_resp.json()["status"] == PackageStatus.REVOKED.value
        assert client.get("/api/v1/updates/packages").json() == []
        assert client.get(f"/api/v1/updates/packages/{pkg_db_id}/download").status_code == 410
    finally:
        client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]


def test_model_catalogue_rbac_403_and_celery_beat_schedule(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every Phase 12 admin route returns 403 for non-admins; Celery beat task is registered."""
    assert "poll-approved-sources-periodic" in celery_app.conf.beat_schedule
    assert (
        celery_app.conf.beat_schedule["poll-approved-sources-periodic"]["task"]
        == "updates.poll_approved_sources"
    )

    u_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="nonadmin.updates@example.org"
    )
    fake_id = str(uuid.uuid4())
    assert (
        client.post(
            "/api/v1/admin/updates/poll",
            json={"source_id": fake_id},
            headers=u_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/updates/runs").status_code == 403
    assert (
        client.post(
            "/api/v1/admin/packages/build",
            json={"version": "1.0.0"},
            headers=u_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/packages").status_code == 403
    assert (
        client.post(
            f"/api/v1/admin/packages/{fake_id}/revoke",
            json={"reason": "No privilege"},
            headers=u_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/models",
            json={
                "name": "Unauthorized Model",
                "role": "llm_qa",
                "provider": "ollama",
                "model_format": "gguf",
                "version_tag": "latest",
                "licence": "Apache-2.0",
            },
            headers=u_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/models").status_code == 403

    # Verify Celery beat task executes cleanly against test DB engine (no active external fetches)
    engine = test_db_session.get_bind()
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    monkeypatch.setattr(updates_service, "get_session_factory", lambda: session_factory)
    storage = client.app.dependency_overrides[get_object_storage]()  # type: ignore[attr-defined]
    monkeypatch.setattr(updates_service, "get_object_storage", lambda: storage)
    task_res = updates_service.poll_approved_sources_task()
    assert task_res == {"polled_sources": 0, "staged_in_review": 0}
