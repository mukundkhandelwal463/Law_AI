"""Phase 8 tests: private case workspaces, image/PDF/TXT upload, analysis & strict 403 IDOR."""

import io
from pathlib import Path

from app.auth.email_service import DevOutboxEmailAdapter
from app.ingestion.service import get_ocr_engine
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.orm import Session
from tests.test_ingestion_review import _FakeOCREngine, _make_text_pdf
from tests.test_retrieval_benchmark import _signup_verify_and_login_user


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 120), "white").save(buf, format="PNG")
    return buf.getvalue()


def test_private_case_intake_image_ocr_analysis_and_public_search_isolation(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Private case uploads extract alleged vs court-found facts & never enter public search."""
    # Anonymous access rejected
    assert client.get("/api/v1/cases").status_code == 401

    u1_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="case_owner_u1@example.org"
    )

    # Create post-July-2024 criminal case workspace
    create_resp = client.post(
        "/api/v1/cases",
        json={
            "title": "Fictional Bail & Quashing Workspace",
            "category": "criminal",
            "user_role": "accused",
            "court_name": "Bombay High Court",
            "state": "Maharashtra",
            "incident_date": "2024-08-15",
            "opposing_party": "State of Fictional",
            "summary": "Accused alleges notice under BNSS was delayed until SecretCaseTerm991.",
            "relief_sought": "Grant anticipatory bail.",
        },
        headers=u1_headers,
    )
    assert create_resp.status_code == 201
    case_id = create_resp.json()["case"]["id"]

    # 1. Upload FIR PDF
    fir_pdf = _make_text_pdf(
        "FIR dated 2024-08-15 under BNS Section 318. Witness statement confirms SecretCaseTerm991."
    )
    up_fir = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={
            "title": "FIR No. 120/2024",
            "case_doc_type": "fir",
            "document_date": "2024-08-15",
            "source_label": "Police Station",
        },
        files={"file": ("fir_120.pdf", fir_pdf, "application/pdf")},
        headers=u1_headers,
    )
    assert up_fir.status_code == 201
    fir_doc_id = up_fir.json()["id"]

    # Same-case duplicate SHA-256 rejected with 409
    dup_fir = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"title": "Duplicate FIR", "case_doc_type": "fir"},
        files={"file": ("fir_copy.pdf", fir_pdf, "application/pdf")},
        headers=u1_headers,
    )
    assert dup_fir.status_code == 409

    # 2. Upload scanned PNG medical record with low OCR confidence -> triggers needs_verification
    app = client.app
    prev_ocr = app.dependency_overrides.get(get_ocr_engine)  # type: ignore[attr-defined]
    app.dependency_overrides[get_ocr_engine] = lambda: _FakeOCREngine(  # type: ignore[attr-defined]
        "Medical inspection dated 2024-08-16 confirms minor abrasion.",
        confidence=62.5,
    )
    try:
        up_img = client.post(
            f"/api/v1/cases/{case_id}/documents",
            data={"title": "Hospital Scan", "case_doc_type": "medical_record"},
            files={"file": ("scan.png", _make_png_bytes(), "image/png")},
            headers=u1_headers,
        )
        assert up_img.status_code == 201
        assert up_img.json()["ocr_used"] is True
        assert up_img.json()["ocr_confidence"] == 62.5
    finally:
        if prev_ocr is not None:
            app.dependency_overrides[get_ocr_engine] = prev_ocr  # type: ignore[attr-defined]
        else:
            app.dependency_overrides.pop(get_ocr_engine, None)  # type: ignore[attr-defined]

    # 3. Upload court order + contract establishing objective & court-found facts + disputed line
    order_txt = (
        b"Court found that initial notice was issued on 2024-08-20.\n"
        b"Accused denied service of prior summons on the disputed address."
    )
    up_order = client.post(
        f"/api/v1/cases/{case_id}/documents",
        data={"title": "Sessions Court Order", "case_doc_type": "court_order"},
        files={"file": ("order.txt", order_txt, "text/plain")},
        headers=u1_headers,
    )
    assert up_order.status_code == 201

    # Run structured case understanding engine
    analysed = client.post(f"/api/v1/cases/{case_id}/analyse", headers=u1_headers)
    assert analysed.status_code == 200
    body = analysed.json()
    assert body["latest_analysis"]["criminal_regime"] == "new_codes"
    codes = body["latest_analysis"]["applicable_codes_json"]
    assert any("Bharatiya Nyaya Sanhita" in c for c in codes)

    fact_cats = {f["fact_category"] for f in body["facts"]}
    assert "user_alleged" in fact_cats
    assert "court_found" in fact_cats
    assert "disputed" in fact_cats

    # Low-confidence PNG must be flagged needs_verification in evidence inventory
    evidence_list = client.get(f"/api/v1/cases/{case_id}/evidence").json()
    scan_ev = next(ev for ev in evidence_list if ev["title"] == "Hospital Scan")
    assert scan_ev["evidence_status"] == "needs_verification"
    assert any(ev["evidence_status"] == "contradictory" for ev in evidence_list)

    # Confirm a fact & confirm a timeline event requiring review
    target_fact = body["facts"][0]
    patch_fact = client.patch(
        f"/api/v1/cases/{case_id}/facts/{target_fact['id']}",
        json={"verified_by_user": True, "user_note": "Confirmed by client"},
        headers=u1_headers,
    )
    assert patch_fact.status_code == 200
    assert patch_fact.json()["verified_by_user"] is True

    timeline = client.get(f"/api/v1/cases/{case_id}/timeline").json()
    assert len(timeline) >= 2
    first_ev = timeline[0]
    patch_ev = client.patch(
        f"/api/v1/cases/{case_id}/events/{first_ev['id']}",
        json={"verification_status": "confirmed"},
        headers=u1_headers,
    )
    assert patch_ev.status_code == 200
    assert patch_ev.json()["verification_status"] == "confirmed"

    # Original private file download works for owner & contains private bytes
    dl = client.get(f"/api/v1/cases/{case_id}/documents/{fir_doc_id}/original")
    assert dl.status_code == 200
    assert dl.content == fir_pdf

    # Private case material MUST NEVER leak into shared legal search or corpus library
    pub_search = client.post(
        "/api/v1/legal/search",
        json={"query": "SecretCaseTerm991"},
    )
    assert pub_search.status_code == 200
    assert pub_search.json()["hits"] == []
    pub_docs = client.get("/api/v1/legal/documents", params={"q": "FIR No. 120/2024"})
    assert pub_docs.status_code == 200
    assert pub_docs.json()["total"] == 0


def test_strict_cross_user_case_isolation_rls_and_delete(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """User 2 gets 403 across all User 1 case endpoints; PostgreSQL RLS DDL present in 0009."""
    _ = test_db_session

    # Verify RLS SQL instructions exist in migration 0009
    mig_path = (
        Path(__file__).resolve().parents[1]
        / "migrations"
        / "versions"
        / "20261218_0009_private_case_workspaces.py"
    )
    mig_src = mig_path.read_text(encoding="utf-8")
    assert "ENABLE ROW LEVEL SECURITY" in mig_src
    assert "app.current_user_id" in mig_src

    u1_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="idor_u1@example.org"
    )
    created = client.post(
        "/api/v1/cases",
        json={"title": "User 1 Private Suit", "category": "civil", "user_role": "plaintiff"},
        headers=u1_headers,
    ).json()
    u1_case_id = created["case"]["id"]
    shared_txt = b"Confidential settlement draft dated 2024-05-01."
    up = client.post(
        f"/api/v1/cases/{u1_case_id}/documents",
        data={"title": "Draft Notice", "case_doc_type": "legal_notice"},
        files={"file": ("notice.txt", shared_txt, "text/plain")},
        headers=u1_headers,
    )
    assert up.status_code == 201
    u1_doc_id = up.json()["id"]
    analysed = client.post(f"/api/v1/cases/{u1_case_id}/analyse", headers=u1_headers).json()
    u1_fact_id = analysed["facts"][0]["id"]
    u1_ev_id = analysed["evidence"][0]["id"]
    u1_event_id = analysed["events"][0]["id"]

    # Switch active session to User 2
    u2_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="idor_u2@example.org"
    )
    assert client.get("/api/v1/cases").json()["total"] == 0

    # Every route on User 1's case returns 403 for User 2
    assert client.get(f"/api/v1/cases/{u1_case_id}").status_code == 403
    assert (
        client.patch(
            f"/api/v1/cases/{u1_case_id}",
            json={"title": "Hijack"},
            headers=u2_headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/cases/{u1_case_id}/documents",
            data={"title": "Hijack Upload", "case_doc_type": "other"},
            files={"file": ("x.txt", b"hello", "text/plain")},
            headers=u2_headers,
        ).status_code
        == 403
    )
    orig_resp = client.get(f"/api/v1/cases/{u1_case_id}/documents/{u1_doc_id}/original")
    assert orig_resp.status_code == 403
    assert client.post(f"/api/v1/cases/{u1_case_id}/analyse", headers=u2_headers).status_code == 403
    assert client.get(f"/api/v1/cases/{u1_case_id}/timeline").status_code == 403
    assert client.get(f"/api/v1/cases/{u1_case_id}/evidence").status_code == 403
    assert (
        client.patch(
            f"/api/v1/cases/{u1_case_id}/facts/{u1_fact_id}",
            json={"verified_by_user": True},
            headers=u2_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/cases/{u1_case_id}/events/{u1_event_id}",
            json={"verification_status": "confirmed"},
            headers=u2_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/api/v1/cases/{u1_case_id}/evidence/{u1_ev_id}",
            json={"notes": "tamper"},
            headers=u2_headers,
        ).status_code
        == 403
    )
    assert client.delete(f"/api/v1/cases/{u1_case_id}", headers=u2_headers).status_code == 403

    # Uploading identical bytes in User 2's own case must succeed (no cross-user dedup leak!)
    u2_case = client.post(
        "/api/v1/cases",
        json={"title": "User 2 Case", "category": "civil", "user_role": "defendant"},
        headers=u2_headers,
    ).json()
    u2_up = client.post(
        f"/api/v1/cases/{u2_case['case']['id']}/documents",
        data={"title": "Identical Bytes Permitted", "case_doc_type": "legal_notice"},
        files={"file": ("notice.txt", shared_txt, "text/plain")},
        headers=u2_headers,
    )
    assert u2_up.status_code == 201

    # Re-login User 1 & permanently delete own case
    login1 = client.post(
        "/api/v1/auth/login",
        json={"email": "idor_u1@example.org", "password": "CitizenStrongPass123"},
    )
    assert login1.status_code == 200
    u1_fresh_headers = {"X-CSRF-Token": login1.json()["csrf_token"]}
    del_resp = client.delete(f"/api/v1/cases/{u1_case_id}", headers=u1_fresh_headers)
    assert del_resp.status_code == 200
    assert client.get(f"/api/v1/cases/{u1_case_id}").status_code == 404
