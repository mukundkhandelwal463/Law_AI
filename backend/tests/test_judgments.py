"""Phase 4 tests: 20-record SC parity & idempotency, search filters, treatments, RBAC."""

import io
import json
import uuid
from pathlib import Path

import pdfplumber
from app.auth.email_service import DevOutboxEmailAdapter
from app.auth.models import UserRole
from app.cli import seed_admin_user
from app.judgments.models import Judgment
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from tests.test_ingestion_review import _make_text_pdf


def _make_multiline_pdf(lines: list[str]) -> bytes:
    """Build a valid multi-line single-page PDF with Helvetica text lines."""
    if len(lines) == 1:
        return _make_text_pdf(lines[0])
    ops = ["BT /F1 11 Tf 50 740 Td 16 TL"]
    for idx, line in enumerate(lines):
        escaped = line.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        if idx == 0:
            ops.append(f"({escaped}) Tj")
        else:
            ops.append(f"T* ({escaped}) Tj")
    ops.append("ET")
    stream = "\n".join(ops).encode("latin-1")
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


def _login_admin(client: TestClient, db: Session) -> dict[str, str]:
    seed_admin_user(
        db,
        email="judgment_admin@example.org",
        full_name="Judgment Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "judgment_admin@example.org", "password": "AdminStrongPassword123"},
    )
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def _write_fictional_sc_archive(archive_dir: Path, count_2024: int = 20) -> list[dict[str, object]]:
    """Generate fictional Supreme Court judgment JSON + PDF pairs for batch import testing."""
    archive_dir.mkdir(parents=True, exist_ok=True)
    expected: list[dict[str, object]] = []

    for idx in range(1, count_2024 + 1):
        stem = f"2024_sc_{idx:03d}"
        pdf_name = f"{stem}.pdf"
        para1 = f"1. This fictional criminal appeal number {idx} arises under Article 21."
        para2 = (
            f"2. Section 318 of Bharatiya Nyaya Sanhita 2023 and reasonable nexus "
            f"test evaluated in matter {idx}."
        )
        para3 = f"3. Appeal {idx} is {'Allowed' if idx % 2 == 0 else 'Dismissed'}."
        pdf_bytes = _make_multiline_pdf([para1, para2, para3])
        (archive_dir / pdf_name).write_bytes(pdf_bytes)

        meta = {
            "external_key": f"sc/2024/{stem}.json",
            "year": 2024,
            "case_title": f"Fictional Appellant {idx} v. State of Sample",
            "case_number": f"Criminal Appeal No. {100 + idx} of 2024",
            "neutral_citation": f"2024 INSC {500 + idx}",
            "reported_citation": f"(2024) 1 SCC {idx}",
            "bench": "Division Bench",
            "judges": ["Justice A. Fictional", "Justice B. Sample"],
            "decision_date": f"2024-08-{(idx % 28) + 1:02d}",
            "disposal": "Allowed" if idx % 2 == 0 else "Dismissed",
            "record_type": "final_judgment",
            "pdf_file": pdf_name,
        }
        (archive_dir / f"{stem}.json").write_text(json.dumps(meta), encoding="utf-8")
        expected.append(meta)

    # Also add one 2023 record to verify year filtering excludes it
    old_pdf = _make_multiline_pdf(["1. Historical 2023 appeal under Article 14."])
    (archive_dir / "2023_sc_001.pdf").write_bytes(old_pdf)
    (archive_dir / "2023_sc_001.json").write_text(
        json.dumps(
            {
                "external_key": "sc/2023/2023_sc_001.json",
                "year": 2023,
                "case_title": "Older 2023 Matter v. Union",
                "case_number": "Civil Appeal No. 1 of 2023",
                "neutral_citation": "2023 INSC 1",
                "judges": ["Justice C. Earlier"],
                "decision_date": "2023-05-10",
                "disposal": "Dismissed",
                "pdf_file": "2023_sc_001.pdf",
            }
        ),
        encoding="utf-8",
    )
    return expected


def test_resumable_idempotent_sc_import_zero_duplicates_and_20_record_pdf_parity(
    client: TestClient,
    test_db_session: Session,
    tmp_path: Path,
) -> None:
    """Acceptance gate: rerunning creates no duplicates; all 20 records match their PDFs."""
    headers = _login_admin(client, test_db_session)
    archive_dir = tmp_path / "sc_archive"
    expected_records = _write_fictional_sc_archive(archive_dir, count_2024=20)

    # Resumable batch 1: limit=10 -> imports 10
    batch1 = client.post(
        "/api/v1/admin/judgments/import-batch",
        json={
            "feed_type": "local_dir",
            "local_directory": str(archive_dir),
            "year_filter": 2024,
            "limit": 10,
            "resume": True,
            "publish_verified": True,
        },
        headers=headers,
    )
    assert batch1.status_code == 200
    assert batch1.json()["processed_count"] == 10
    assert batch1.json()["failed_count"] == 0

    # Resumable batch 2: limit=20 with resume=True -> imports remaining 10 (total 20)
    batch2 = client.post(
        "/api/v1/admin/judgments/import-batch",
        json={
            "feed_type": "local_dir",
            "local_directory": str(archive_dir),
            "year_filter": 2024,
            "limit": 20,
            "resume": True,
            "publish_verified": True,
        },
        headers=headers,
    )
    assert batch2.status_code == 200
    assert batch2.json()["processed_count"] == 10

    # Re-run full batch with resume=False -> idempotent SHA-256/key dedup skips all 20
    rerun = client.post(
        "/api/v1/admin/judgments/import-batch",
        json={
            "feed_type": "local_dir",
            "local_directory": str(archive_dir),
            "year_filter": 2024,
            "limit": 50,
            "resume": False,
            "publish_verified": True,
        },
        headers=headers,
    )
    assert rerun.status_code == 200
    assert rerun.json()["processed_count"] == 0
    assert rerun.json()["skipped_count"] == 20

    total_in_db = int(
        test_db_session.execute(select(func.count()).select_from(Judgment)).scalar_one()
    )
    assert total_in_db == 20

    # Verify ALL 20 sampled records match their stored PDFs and metadata
    search = client.post(
        "/api/v1/judgments/search",
        json={"page": 1, "page_size": 25},
    )
    assert search.status_code == 200
    assert search.json()["total"] == 20

    expected_by_cit = {str(item["neutral_citation"]): item for item in expected_records}
    for summary in search.json()["items"]:
        detail = client.get(f"/api/v1/judgments/{summary['id']}").json()
        meta = expected_by_cit[detail["neutral_citation"]]
        assert detail["case_title"] == meta["case_title"]
        assert detail["case_number"] == meta["case_number"]
        assert "CC BY 4.0" in (detail["attribution"] or "")
        assert detail["ai_summary"] is None

        pdf_resp = client.get(f"/api/v1/judgments/{summary['id']}/pdf")
        assert pdf_resp.status_code == 200
        with pdfplumber.open(io.BytesIO(pdf_resp.content)) as pdf:
            pdf_text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        joined_paras = " ".join(p["text"] for p in detail["paragraphs"])
        assert "reasonable nexus" in pdf_text
        assert "reasonable nexus" in joined_paras
        assert len(detail["paragraphs"]) == 3


def test_judgment_search_filters_treatments_similarity_and_unapproved_isolation(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Search filters, verified treatments, similarity, and unapproved hiding work cleanly."""
    headers = _login_admin(client, test_db_session)

    # Create Supreme Court + source + two published judgments + one unapproved judgment
    court_resp = client.post(
        "/api/v1/admin/courts",
        json={
            "name": "Supreme Court of India",
            "short_code": "SCI",
            "level": "supreme_court",
            "official_url": "https://www.sci.gov.in/",
            "binding_scope": "Binding under Article 141",
        },
        headers=headers,
    )
    assert court_resp.status_code == 201
    court_id = court_resp.json()["id"]

    src_resp = client.post(
        "/api/v1/admin/sources",
        json={
            "name": "e-SCR Portal",
            "source_kind": "official",
            "base_url": "https://scr.sci.gov.in/",
            "licence": "Official Court Record",
        },
        headers=headers,
    )
    source_id = src_resp.json()["id"]

    def _upload_and_register(
        *,
        title: str,
        case_num: str,
        cit: str,
        pdf_lines: list[str],
        approve: bool,
    ) -> str:
        up = client.post(
            "/api/v1/admin/ingestion/upload",
            data={"source_id": source_id, "doc_type": "judgment", "title": title},
            files={"file": (f"{cit}.pdf", _make_multiline_pdf(pdf_lines), "application/pdf")},
            headers=headers,
        )
        assert up.status_code == 201
        doc_id = up.json()["document"]["id"]
        if approve:
            assert (
                client.post(
                    f"/api/v1/admin/review/{doc_id}/approve",
                    json={"publish_immediately": True},
                    headers=headers,
                ).status_code
                == 200
            )
        reg = client.post(
            "/api/v1/admin/judgments",
            json={
                "document_id": doc_id,
                "court_id": court_id,
                "record_type": "final_judgment",
                "case_title": title,
                "case_number": case_num,
                "neutral_citation": cit,
                "judges": ["Justice D. Precedent"],
                "decision_date": "2024-09-15",
                "disposal": "Allowed",
            },
            headers=headers,
        )
        assert reg.status_code == 201
        return str(reg.json()["id"])

    j1_id = _upload_and_register(
        title="Earlier Privacy Benchmark v. State",
        case_num="WP (C) 10 of 2020",
        cit="2020 INSC 100",
        pdf_lines=[
            "1. Article 21 protects personal liberty and informational privacy.",
            "2. Reasonable nexus and proportionality are mandatory.",
        ],
        approve=True,
    )
    j2_id = _upload_and_register(
        title="Later Liberty Case v. Union",
        case_num="WP (C) 22 of 2024",
        cit="2024 INSC 220",
        pdf_lines=[
            "1. Following Article 21 principles from 2020 INSC 100.",
            "2. Proportionality threshold applied strictly.",
        ],
        approve=True,
    )
    j_unapproved_id = _upload_and_register(
        title="Unapproved Draft Judgment",
        case_num="CA 999 of 2024",
        cit="2024 INSC 999",
        pdf_lines=["1. Secret unverified text under Article 21."],
        approve=False,
    )

    # Unapproved judgment must NOT be searchable or accessible
    assert client.get(f"/api/v1/judgments/{j_unapproved_id}").status_code == 404
    assert client.get(f"/api/v1/judgments/{j_unapproved_id}/pdf").status_code == 404

    # Add verified precedent treatment j2 -> followed j1 at para 1
    treat = client.post(
        f"/api/v1/admin/judgments/{j2_id}/treatments",
        json={
            "earlier_judgment_id": j1_id,
            "relation": "followed",
            "evidence_para": 1,
            "evidence_quote": "Following Article 21 principles from 2020 INSC 100.",
        },
        headers=headers,
    )
    assert treat.status_code == 201

    # Exact phrase + article filter
    search = client.post(
        "/api/v1/judgments/search",
        json={"q": '"reasonable nexus"', "article": "21", "judge": "Precedent"},
    )
    assert search.status_code == 200
    assert search.json()["total"] == 1
    assert search.json()["items"][0]["id"] == j1_id

    # Citations & subsequent verified treatment visible on earlier judgment
    cits = client.get(f"/api/v1/judgments/{j1_id}/citations")
    assert cits.status_code == 200
    assert len(cits.json()["treatments_received"]) == 1
    assert cits.json()["treatments_received"][0]["relation"] == "followed"
    assert cits.json()["treatments_received"][0]["evidence_para"] == 1

    # Metadata similarity finds j2 from j1 via shared Article 21
    sim = client.post("/api/v1/judgments/similar", json={"judgment_id": j1_id})
    assert sim.status_code == 200
    assert any(item["judgment"]["id"] == j2_id for item in sim.json()["items"])


def test_normal_user_gets_403_on_phase_4_admin_judgment_routes(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Normal user receives 403 on all /api/v1/admin/courts and /admin/judgments/* endpoints."""
    client.post(
        "/api/v1/auth/signup",
        json={
            "email": "citizen_j@example.com",
            "full_name": "Citizen Judgment",
            "password": "StrongLegalPass123",
            "role": "user",
            "accepted_online_notice": True,
        },
    )
    token = dev_email_outbox.messages[-1].token
    client.post("/api/v1/auth/verify-email", json={"token": token})
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "citizen_j@example.com", "password": "StrongLegalPass123"},
    )
    headers = {"X-CSRF-Token": login.json()["csrf_token"]}
    fake_id = str(uuid.uuid4())

    assert (
        client.post(
            "/api/v1/admin/courts",
            json={
                "name": "Test Court",
                "short_code": "TC",
                "level": "high_court",
                "binding_scope": "State",
            },
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/judgments",
            json={
                "document_id": fake_id,
                "court_id": fake_id,
                "case_title": "X v Y",
                "case_number": "1/2024",
            },
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/judgments/{fake_id}/treatments",
            json={
                "earlier_judgment_id": fake_id,
                "relation": "followed",
                "evidence_para": 1,
            },
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/judgments/import-batch",
            json={"feed_type": "local_dir", "local_directory": "."},
            headers=headers,
        ).status_code
        == 403
    )
