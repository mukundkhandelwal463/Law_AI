"""Phase 3 tests: Constitution Article 21, parsers, date-aware versions, BNS/IPC, RBAC."""

import uuid

from app.auth.email_service import DevOutboxEmailAdapter
from app.auth.models import UserRole
from app.cli import seed_admin_user
from app.legal.models import ActKind
from app.legal.parser import parse_legal_structure
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _login_admin(client: TestClient, db: Session) -> dict[str, str]:
    seed_admin_user(
        db,
        email="legal_admin@example.org",
        full_name="Legal Corpus Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    resp = client.post(
        "/api/v1/auth/login",
        json={"email": "legal_admin@example.org", "password": "AdminStrongPassword123"},
    )
    assert resp.status_code == 200
    return {"X-CSRF-Token": resp.json()["csrf_token"]}


def _ingest_and_publish_text(
    client: TestClient,
    headers: dict[str, str],
    *,
    source_id: str,
    doc_type: str,
    title: str,
    text: str,
    source_url: str,
) -> str:
    up = client.post(
        "/api/v1/admin/ingestion/upload",
        data={
            "source_id": source_id,
            "doc_type": doc_type,
            "title": title,
            "language": "en",
            "source_url": source_url,
        },
        files={
            "file": (f"{title.lower().replace(' ', '_')}.txt", text.encode("utf-8"), "text/plain")
        },
        headers=headers,
    )
    assert up.status_code == 201
    doc_id = str(up.json()["document"]["id"])
    approve = client.post(
        f"/api/v1/admin/review/{doc_id}/approve",
        json={"publish_immediately": True, "notes": "Verified official text"},
        headers=headers,
    )
    assert approve.status_code == 200
    return doc_id


def test_constitution_article_21_matches_official_text_and_historical_lookup(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Acceptance gate: Article 21 matches official text; historical date resolution works."""
    headers = _login_admin(client, test_db_session)
    src_resp = client.post(
        "/api/v1/admin/sources",
        json={
            "name": "Legislative Department",
            "source_kind": "official",
            "base_url": "https://legislative.gov.in/",
            "licence": "Official Government Text",
            "requires_permission_record": False,
        },
        headers=headers,
    )
    assert src_resp.status_code == 201
    source_id = src_resp.json()["id"]

    constitution_text = (
        "PART III — FUNDAMENTAL RIGHTS\n"
        "Article 14. Equality before law\n"
        "The State shall not deny to any person equality before the law or the equal "
        "protection of the laws within the territory of India.\n\n"
        "Article 21. Protection of life and personal liberty\n"
        "No person shall be deprived of his life or personal liberty except according to "
        "procedure established by law.\n"
    )
    doc_id = _ingest_and_publish_text(
        client,
        headers,
        source_id=source_id,
        doc_type="constitution",
        title="Constitution of India — Part III",
        text=constitution_text,
        source_url="https://legislative.gov.in/constitution-of-india/",
    )

    parse_resp = client.post(
        f"/api/v1/admin/legislation/parse-document/{doc_id}",
        json={
            "short_title": "Constitution of India",
            "act_number": "Constitution",
            "year": 1950,
            "kind": "constitution",
            "jurisdiction": "central",
            "commencement_date": "1950-01-26",
            "official_source_url": "https://legislative.gov.in/constitution-of-india/",
            "publish": True,
        },
        headers=headers,
    )
    assert parse_resp.status_code == 201
    assert parse_resp.json()["provisions_created"] == 3

    # Exact Article 21 lookup matches official verbatim text
    art21 = client.get("/api/v1/constitution/21", params={"as_of": "1978-01-25"})
    assert art21.status_code == 200
    art21_data = art21.json()
    assert (
        art21_data["article"]["resolved_version"]["text"]
        == "No person shall be deprived of his life or personal liberty except according to "
        "procedure established by law."
    )
    assert art21_data["article"]["historical_status"] == "resolved_as_of_date"
    assert (
        art21_data["act"]["official_source_url"]
        == "https://legislative.gov.in/constitution-of-india/"
    )

    # Pre-1950 historical query explicitly flags missing historical version
    pre_const = client.get("/api/v1/constitution/21", params={"as_of": "1949-01-01"})
    assert pre_const.status_code == 200
    assert pre_const.json()["article"]["resolved_version"] is None
    assert pre_const.json()["article"]["historical_status"] == "missing_historical_version"
    assert "1950-01-26" in pre_const.json()["article"]["date_warning"]

    # Constitution explorer supports keyword search
    search_res = client.get("/api/v1/constitution", params={"q": "personal liberty"})
    assert search_res.status_code == 200
    assert len(search_res.json()["provisions"]) == 1
    assert search_res.json()["provisions"][0]["number"] == "21"


def test_historical_act_version_resolution_comparison_and_draft_isolation(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """Past-date queries return that date's exact version; draft Acts remain hidden."""
    headers = _login_admin(client, test_db_session)

    # Draft (in_review) Act must NOT appear in user legislation endpoints
    draft_act = client.post(
        "/api/v1/admin/legislation/acts",
        json={
            "short_title": "Unpublished Draft Act",
            "year": 2025,
            "kind": "central_act",
            "jurisdiction": "central",
            "status": "in_review",
        },
        headers=headers,
    )
    assert draft_act.status_code == 201
    draft_id = draft_act.json()["id"]
    assert client.get("/api/v1/legislation").json()["total"] == 0
    assert client.get(f"/api/v1/legislation/{draft_id}").status_code == 404

    # Published Act with two dated provision versions (e.g., pre- vs post-amendment fixture)
    pub_act = client.post(
        "/api/v1/admin/legislation/acts",
        json={
            "short_title": "Fictional Statutory Version Test Act",
            "act_number": "Act 1 of 1980",
            "year": 1980,
            "kind": "central_act",
            "jurisdiction": "central",
            "enactment_date": "1980-03-01",
            "assent_date": "1980-03-10",
            "publication_date": "1980-03-12",
            "commencement_date": "1980-04-01",
            "official_source_url": "https://www.indiacode.nic.in/",
            "status": "published",
        },
        headers=headers,
    )
    assert pub_act.status_code == 201
    act_id = pub_act.json()["id"]

    prov_resp = client.post(
        f"/api/v1/admin/legislation/acts/{act_id}/provisions",
        json={
            "kind": "section",
            "number": "10",
            "heading": "Penalty for breach",
            "text": "Original 1980 statutory text: fine up to five hundred rupees.",
            "effective_from": "1980-04-01",
            "change_note": "Original enactment",
        },
        headers=headers,
    )
    assert prov_resp.status_code == 201
    prov_id = prov_resp.json()["id"]

    # Append amendment version effective 2015-05-01 without overwriting 1980 version
    ver2_resp = client.post(
        f"/api/v1/admin/legislation/provisions/{prov_id}/versions",
        json={
            "text": "Amended 2015 statutory text: fine up to ten thousand rupees.",
            "effective_from": "2015-05-01",
            "change_note": "Amended by 2015 Amendment Act",
        },
        headers=headers,
    )
    assert ver2_resp.status_code == 201
    assert ver2_resp.json()["version_number"] == 2

    amend_resp = client.post(
        "/api/v1/admin/legislation/amendments",
        json={
            "target_act_id": act_id,
            "title": "Test Amendment Act, 2015",
            "amending_act_number": "Act 12 of 2015",
            "commencement_date": "2015-05-01",
            "affected_provisions": ["Section 10"],
        },
        headers=headers,
    )
    assert amend_resp.status_code == 201

    # Query before amendment (2000-01-01) returns 1980 text
    past_detail = client.get(f"/api/v1/legislation/{act_id}", params={"as_of": "2000-01-01"})
    assert past_detail.status_code == 200
    assert (
        past_detail.json()["provisions"][0]["resolved_version"]["text"]
        == "Original 1980 statutory text: fine up to five hundred rupees."
    )

    # Query on/after amendment (2015-05-01) returns 2015 text
    new_detail = client.get(f"/api/v1/legislation/{act_id}", params={"as_of": "2015-05-01"})
    assert new_detail.status_code == 200
    assert (
        new_detail.json()["provisions"][0]["resolved_version"]["text"]
        == "Amended 2015 statutory text: fine up to ten thousand rupees."
    )

    # Compare across both dates
    cmp_resp = client.get(
        f"/api/v1/legislation/{act_id}/provisions/{prov_id}/compare",
        params={"from_date": "2000-01-01", "to_date": "2015-05-01"},
    )
    assert cmp_resp.status_code == 200
    assert cmp_resp.json()["text_changed"] is True

    # Full version timeline preserves both versions and amendment record
    versions_resp = client.get(f"/api/v1/legislation/{act_id}/versions")
    assert versions_resp.status_code == 200
    assert len(versions_resp.json()["provisions"][0]["versions"]) == 2
    assert len(versions_resp.json()["amendments"]) == 1


def test_criminal_code_transition_date_check_and_parser_warnings(client: TestClient) -> None:
    """1 July 2024 criminal code boundary asks for missing date and switches correctly."""
    missing = client.get("/api/v1/legal/criminal-code-check")
    assert missing.status_code == 200
    assert missing.json()["requires_event_date"] is True
    assert missing.json()["regime"] == "date_required"

    legacy = client.get("/api/v1/legal/criminal-code-check", params={"event_date": "2024-06-30"})
    assert legacy.status_code == 200
    assert legacy.json()["regime"] == "legacy_codes"
    assert any("IPC" in code for code in legacy.json()["applicable_codes"])

    modern = client.get("/api/v1/legal/criminal-code-check", params={"event_date": "2024-07-01"})
    assert modern.status_code == 200
    assert modern.json()["regime"] == "new_codes"
    assert any("BNS" in code for code in modern.json()["applicable_codes"])

    # Parser detects India Code section style + Proviso + Explanation + out-of-order warning
    sample = (
        "CHAPTER II — GENERAL\n"
        "10. Sample Heading.— Text of section ten.\n"
        "Provided that an exception applies here.\n"
        "Explanation.— Clarifying note.\n"
        "5. Out of order section.— Should trigger warning.\n"
    )
    parsed = parse_legal_structure(sample, ActKind.CENTRAL_ACT)
    assert any("unordered_provision_numbers:5" in w for w in parsed.warnings)
    sec10 = next(p for p in parsed.provisions if p.number == "10")
    assert len(sec10.children) == 2


def test_normal_user_gets_403_on_all_phase_3_admin_legislation_routes(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Normal user receives 403 on all /api/v1/admin/legislation/* endpoints."""
    client.post(
        "/api/v1/auth/signup",
        json={
            "email": "citizen_leg@example.com",
            "full_name": "Citizen Legal",
            "password": "StrongLegalPass123",
            "role": "user",
            "accepted_online_notice": True,
        },
    )
    token = dev_email_outbox.messages[-1].token
    client.post("/api/v1/auth/verify-email", json={"token": token})
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "citizen_leg@example.com", "password": "StrongLegalPass123"},
    )
    headers = {"X-CSRF-Token": login.json()["csrf_token"]}
    fake_id = str(uuid.uuid4())

    assert (
        client.post(
            "/api/v1/admin/legislation/acts",
            json={"short_title": "Test", "year": 2024},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/legislation/parse-document/{fake_id}",
            json={"short_title": "Test", "year": 2024},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/legislation/acts/{fake_id}/provisions",
            json={"number": "1", "heading": "H", "text": "T"},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            f"/api/v1/admin/legislation/provisions/{fake_id}/versions",
            json={"text": "T", "effective_from": "2024-01-01"},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/legislation/amendments",
            json={"target_act_id": fake_id, "title": "A"},
            headers=headers,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/admin/legislation/notifications",
            json={"notification_number": "N1", "title": "T", "issued_by": "Min"},
            headers=headers,
        ).status_code
        == 403
    )
