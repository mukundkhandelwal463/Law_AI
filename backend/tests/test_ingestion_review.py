"""Phase 2 tests: upload validation, dedup, PDF/DOCX/OCR extraction, review, and RBAC."""

import io
import uuid

import docx
from app.auth.email_service import DevOutboxEmailAdapter
from app.auth.models import UserRole
from app.cli import seed_admin_user
from app.ingestion.ocr import OCREngine, OCRPageResult
from app.ingestion.service import get_ocr_engine
from app.ingestion.validation import EICAR_TEST_SIGNATURE
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session


def _make_text_pdf(text: str) -> bytes:
    """Build a minimal valid single-page PDF containing selectable text."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        (
            f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream\nendobj\n"
        ),
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objects:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode(
            "ascii"
        )
    )
    return bytes(out)


def _make_scanned_pdf() -> bytes:
    """Build a valid single-page image-only PDF with zero selectable text."""
    buf = io.BytesIO()
    Image.new("RGB", (600, 200), "white").save(buf, format="PDF")
    return buf.getvalue()


def _make_docx_bytes(paragraph_text: str) -> bytes:
    buf = io.BytesIO()
    document = docx.Document()
    document.add_paragraph(paragraph_text)
    document.save(buf)
    return buf.getvalue()


class _FakeOCREngine(OCREngine):
    def __init__(self, text: str, confidence: float, available: bool = True) -> None:
        self._text = text
        self._confidence = confidence
        self._available = available

    def is_available(self) -> bool:
        return self._available

    def ocr_image(self, image: Image.Image, language: str = "eng") -> OCRPageResult:
        _ = image, language
        if not self._available:
            return OCRPageResult(text="", confidence=None, available=False, warning="unavailable")
        return OCRPageResult(text=self._text, confidence=self._confidence, available=True)


def _login_admin(client: TestClient, db: Session) -> dict[str, str]:
    seed_admin_user(
        db,
        email="ingest_admin@example.org",
        full_name="Ingestion Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "ingest_admin@example.org", "password": "AdminStrongPassword123"},
    )
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def _create_source(client: TestClient, headers: dict[str, str], name: str = "India Code") -> str:
    resp = client.post(
        "/api/v1/admin/sources",
        json={
            "name": name,
            "source_kind": "official",
            "base_url": "https://www.indiacode.nic.in/",
            "licence": "Government Official Publication",
            "terms_note": "Verify commencement date against Gazette.",
            "requires_permission_record": False,
        },
        headers=headers,
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def test_text_pdf_and_scanned_pdf_go_from_upload_to_approved_and_unapproved_stays_hidden(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Acceptance gate: text & scanned PDFs ingest, dedup works, unapproved text not searchable."""
    headers = _login_admin(client, test_db_session)
    source_id = _create_source(client, headers)

    # 1. Text PDF upload -> extracted -> in_review -> NOT searchable yet
    text_pdf = _make_text_pdf(
        "Article 21 Protection of life and personal liberty under Constitution of India"
    )
    upload1 = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "constitution",
            "title": "Constitution Article 21",
            "language": "en",
            "source_url": "https://legislative.gov.in/",
        },
        files={"file": ("article21.pdf", text_pdf, "application/pdf")},
        headers=headers,
    )
    assert upload1.status_code == 201
    doc1 = upload1.json()["document"]
    assert doc1["status"] == "in_review"
    assert doc1["authority_level"] == "primary"
    assert doc1["ocr_used"] is False

    # Unapproved text must NOT appear in searchable corpus
    pre_search = client.get("/api/v1/legal/documents", params={"q": "personal liberty"})
    assert pre_search.status_code == 200
    assert pre_search.json()["total"] == 0

    # Duplicate SHA-256 must be rejected with 409
    dup_upload = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "constitution",
            "title": "Duplicate Article 21",
            "language": "en",
        },
        files={"file": ("article21_copy.pdf", text_pdf, "application/pdf")},
        headers=headers,
    )
    assert dup_upload.status_code == 409
    assert dup_upload.json()["code"] == "duplicate_document"

    # Admin inspects side-by-side detail + original file stream, then approves
    detail1 = client.get(f"/api/v1/admin/documents/{doc1['id']}")
    assert detail1.status_code == 200
    assert "Article 21" in detail1.json()["extracted_text"]
    orig1 = client.get(f"/api/v1/admin/documents/{doc1['id']}/original")
    assert orig1.status_code == 200
    assert orig1.content.startswith(b"%PDF-")

    approve1 = client.post(
        f"/api/v1/admin/review/{doc1['id']}/approve",
        json={"publish_immediately": True, "notes": "Verified against official text"},
        headers=headers,
    )
    assert approve1.status_code == 200
    assert approve1.json()["status"] == "published"

    post_search = client.get("/api/v1/legal/documents", params={"q": "personal liberty"})
    assert post_search.status_code == 200
    assert post_search.json()["total"] == 1
    assert post_search.json()["items"][0]["id"] == doc1["id"]

    # 2. Scanned PDF with high-confidence OCR -> in_review -> approved
    app = client.app
    app.dependency_overrides[get_ocr_engine] = lambda: _FakeOCREngine(  # type: ignore[attr-defined]
        text="Supreme Court judgment paragraph one scanned copy",
        confidence=91.4,
        available=True,
    )
    scanned_pdf = _make_scanned_pdf()
    upload2 = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "judgment",
            "title": "Fictional Scanned Judgment 2024",
            "language": "en",
        },
        files={"file": ("../../scanned_case.pdf", scanned_pdf, "application/pdf")},
        headers=headers,
    )
    assert upload2.status_code == 201
    doc2 = upload2.json()["document"]
    assert doc2["ocr_used"] is True
    assert doc2["ocr_confidence"] == 91.4
    assert doc2["status"] == "in_review"
    assert doc2["original_filename"] == "scanned_case.pdf"

    approve2 = client.post(
        f"/api/v1/admin/review/{doc2['id']}/approve",
        json={"publish_immediately": False, "notes": "OCR verified"},
        headers=headers,
    )
    assert approve2.status_code == 200
    assert approve2.json()["status"] == "approved"

    # Both approved/published docs are searchable; system status reflects real counts
    sys_status = client.get("/api/v1/system/status").json()
    assert sys_status["corpus_counts"]["constitution_articles"] == 1
    assert sys_status["corpus_counts"]["judgments"] == 1


def test_low_confidence_ocr_routes_to_ocr_required_and_rejected_is_terminal(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Low-confidence OCR enters ocr_required; rejected documents cannot be approved."""
    headers = _login_admin(client, test_db_session)
    source_id = _create_source(client, headers, name="e-SCR")

    app = client.app
    app.dependency_overrides[get_ocr_engine] = lambda: _FakeOCREngine(  # type: ignore[attr-defined]
        text="Garbled low confidence scan text",
        confidence=48.0,
        available=True,
    )
    upload = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "judgment",
            "title": "Low Confidence Scan",
            "language": "en",
        },
        files={"file": ("blurry.pdf", _make_scanned_pdf(), "application/pdf")},
        headers=headers,
    )
    assert upload.status_code == 201
    doc = upload.json()["document"]
    assert doc["status"] == "ocr_required"
    assert upload.json()["job"]["status"] == "needs_ocr"
    assert any("low_ocr_confidence" in w for w in (doc["extraction_warnings"] or []))

    reject_resp = client.post(
        f"/api/v1/admin/review/{doc['id']}/reject",
        json={"notes": "Scan unreadable; re-acquire official copy."},
        headers=headers,
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["status"] == "rejected"

    # Terminal check: cannot approve a rejected document
    approve_after_reject = client.post(
        f"/api/v1/admin/review/{doc['id']}/approve",
        json={"publish_immediately": True},
        headers=headers,
    )
    assert approve_after_reject.status_code == 409
    assert approve_after_reject.json()["code"] == "invalid_status_transition"
    assert client.get("/api/v1/legal/documents").json()["total"] == 0


def test_docx_upload_supersession_and_withdraw_keep_history_but_remove_from_search(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """DOCX extraction works; superseding and withdrawing preserve history and hide old docs."""
    headers = _login_admin(client, test_db_session)
    source_id = _create_source(client, headers, name="Legislative Department")

    docx_v1 = _make_docx_bytes("Section 420 older criminal provision text for version one.")
    up1 = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "legislation",
            "title": "Sample Act v1",
            "language": "en",
        },
        files={
            "file": (
                "act_v1.docx",
                docx_v1,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers,
    )
    assert up1.status_code == 201
    doc1_id = up1.json()["document"]["id"]
    assert (
        client.post(
            f"/api/v1/admin/review/{doc1_id}/approve",
            json={"publish_immediately": True},
            headers=headers,
        ).status_code
        == 200
    )

    # Supersede with v2
    docx_v2 = _make_docx_bytes("Section 318 revised BNS criminal provision text version two.")
    up2 = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "legislation",
            "title": "Sample Act v2",
            "language": "en",
            "supersedes_document_id": doc1_id,
        },
        files={
            "file": (
                "act_v2.docx",
                docx_v2,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
        headers=headers,
    )
    assert up2.status_code == 201
    doc2_id = up2.json()["document"]["id"]
    assert up2.json()["document"]["version"] == 2

    assert (
        client.post(
            f"/api/v1/admin/review/{doc2_id}/approve",
            json={"publish_immediately": True},
            headers=headers,
        ).status_code
        == 200
    )

    # Only v2 is searchable; v1 is superseded in DB
    search = client.get("/api/v1/legal/documents").json()
    assert search["total"] == 1
    assert search["items"][0]["id"] == doc2_id
    assert client.get(f"/api/v1/admin/documents/{doc1_id}").json()["status"] == "superseded"

    # Withdrawing v2 removes it from active search while preserving record
    withdraw = client.post(
        f"/api/v1/admin/documents/{doc2_id}/withdraw",
        json={"notes": "Superseded by Gazette erratum"},
        headers=headers,
    )
    assert withdraw.status_code == 200
    assert withdraw.json()["status"] == "withdrawn"
    assert client.get("/api/v1/legal/documents").json()["total"] == 0


def test_malicious_and_disguised_files_rejected_and_normal_users_get_403_on_ingestion(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
    test_db_session: Session,
) -> None:
    """Disguised/EICAR uploads rejected; normal users get 403 on all Phase 2 admin endpoints."""
    headers = _login_admin(client, test_db_session)
    source_id = _create_source(client, headers, name="eCourts")

    # Disguised executable renamed to .pdf
    bad_pdf = client.post(
        "/api/v1/admin/ingestion/upload",
        data={"source_id": source_id, "doc_type": "judgment", "title": "Fake PDF"},
        files={"file": ("evil.pdf", b"MZ\x90\x00not a real pdf", "application/pdf")},
        headers=headers,
    )
    assert bad_pdf.status_code == 400
    assert bad_pdf.json()["code"] == "invalid_pdf_header"

    # EICAR test signature inside .txt
    eicar_txt = client.post(
        "/api/v1/admin/ingestion/upload",
        data={"source_id": source_id, "doc_type": "notification", "title": "EICAR TXT"},
        files={"file": ("notice.txt", EICAR_TEST_SIGNATURE, "text/plain")},
        headers=headers,
    )
    assert eicar_txt.status_code == 400
    assert eicar_txt.json()["code"] == "malware_detected"

    # Book doc_type enforces secondary authority_level automatically
    book_txt = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": "book",
            "title": "Licensed Constitutional Commentary",
        },
        files={"file": ("book_sample.txt", b"Secondary commentary sample text.", "text/plain")},
        headers=headers,
    )
    assert book_txt.status_code == 201
    assert book_txt.json()["document"]["authority_level"] == "secondary"

    client.post("/api/v1/auth/logout", headers=headers)

    # Normal user gets 403 on every Phase 2 admin route
    client.post(
        "/api/v1/auth/signup",
        json={
            "email": "normal_ingest@example.com",
            "full_name": "Normal User",
            "password": "StrongLegalPass123",
            "role": "user",
            "accepted_online_notice": True,
        },
    )
    token = dev_email_outbox.messages[-1].token
    client.post("/api/v1/auth/verify-email", json={"token": token})
    user_login = client.post(
        "/api/v1/auth/login",
        json={"email": "normal_ingest@example.com", "password": "StrongLegalPass123"},
    )
    user_headers = {"X-CSRF-Token": user_login.json()["csrf_token"]}
    fake_id = str(uuid.uuid4())

    assert client.get("/api/v1/admin/sources").status_code == 403
    assert (
        client.post(
            "/api/v1/admin/sources",
            json={
                "name": "Unauthorized",
                "source_kind": "official",
                "base_url": "https://example.com/",
                "licence": "Public",
            },
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/ingestion/upload",
            data={"source_id": source_id, "doc_type": "judgment", "title": "Hack"},
            files={"file": ("a.txt", b"hello world legal text", "text/plain")},
            headers=user_headers,
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/ingestion/jobs").status_code == 403
    assert client.get("/api/v1/admin/review-queue").status_code == 403
    assert client.get(f"/api/v1/admin/documents/{fake_id}").status_code == 403
    assert client.get(f"/api/v1/admin/documents/{fake_id}/original").status_code == 403
    assert (
        client.post(
            f"/api/v1/admin/review/{fake_id}/approve",
            json={"publish_immediately": True},
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/review/{fake_id}/reject",
            json={"notes": "no access"},
            headers=user_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/documents/{fake_id}/withdraw",
            json={"notes": "no access"},
            headers=user_headers,
        ).status_code
        == 403
    )
