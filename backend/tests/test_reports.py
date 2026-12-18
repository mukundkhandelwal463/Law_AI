"""Phase 10 tests: all 7 ReportLab PDF templates, Hindi Unicode, async enqueue & RLS/isolation."""

import io
import uuid

import pdfplumber
import pytest
from app.auth.email_service import DevOutboxEmailAdapter
from app.core.config import get_settings
from app.ingestion.service import get_object_storage
from app.reports import service as reports_service
from app.reports.models import CaseReport, ReportStatus, ReportType
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker
from tests.test_case_intelligence import _seed_precedent_and_penalty_corpus
from tests.test_retrieval_benchmark import _login_admin, _signup_verify_and_login_user


def test_all_seven_report_templates_hindi_and_owner_isolation(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """All 7 templates render valid TOC-backed PDFs with Devanagari support & strict 403 guard."""
    _login_admin(client, test_db_session)
    _seed_precedent_and_penalty_corpus(test_db_session)

    client.cookies.clear()
    u1_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="advocate.reports.a@example.org"
    )
    create_resp = client.post(
        "/api/v1/cases",
        json={
            "title": "Cheque & Bail Matter — अनुच्छेद 21 व्यक्तिगत स्वतंत्रता",
            "category": "criminal",
            "user_role": "accused",
            "court_name": "Bombay High Court",
            "state": "Maharashtra",
            "incident_date": "2024-08-15",
            "summary": (
                "Applicant seeks anticipatory bail under BNS Section 318 and defends NI Act 138."
            ),
            "relief_sought": "Anticipatory Bail and Quashing",
        },
        headers=u1_headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    case_id = create_resp.json()["case"]["id"]

    # Attach private document and run full intelligence stack (Phases 8 & 9)
    doc_bytes = (
        b"FIR dated 2024-08-15 alleges offences under BNS Section 318 and Section 138 NI Act.\n"
        b"Cheque dishonour notice sent on 2024-08-20.\n"
        b"Court order noted medical emergency and petitioner appeared voluntarily."
    )
    up_resp = client.post(
        f"/api/v1/cases/{case_id}/documents",
        files={"file": ("fir_and_notice.txt", doc_bytes, "text/plain")},
        data={
            "case_doc_type": "fir",
            "title": "Primary FIR and Notice",
            "document_date": "2024-08-15",
        },
        headers=u1_headers,
    )
    assert up_resp.status_code == 201, up_resp.text
    assert client.post(f"/api/v1/cases/{case_id}/analyse", headers=u1_headers).status_code == 200
    assert (
        client.post(f"/api/v1/cases/{case_id}/similar-cases", headers=u1_headers).status_code == 200
    )
    assert client.post(f"/api/v1/cases/{case_id}/strategy", headers=u1_headers).status_code == 200
    assert (
        client.post(
            f"/api/v1/cases/{case_id}/risk-analysis",
            json={
                "claimed_principal_inr": 250000,
                "annual_interest_rate_pct": 9,
                "duration_years": 2,
            },
            headers=u1_headers,
        ).status_code
        == 200
    )

    generated_ids: list[str] = []
    for tpl in ReportType:
        lang = "hi" if tpl == ReportType.COMPLETE_LITIGATION_INTELLIGENCE else "en"
        rep_resp = client.post(
            f"/api/v1/cases/{case_id}/reports",
            json={"report_type": tpl.value, "language": lang},
            headers=u1_headers,
        )
        assert rep_resp.status_code == 201, rep_resp.text
        rep_data = rep_resp.json()
        assert rep_data["status"] == ReportStatus.COMPLETED.value
        assert rep_data["report_type"] == tpl.value
        assert rep_data["language"] == lang
        assert rep_data["sha256"] and len(rep_data["sha256"]) == 64
        assert (rep_data["file_size_bytes"] or 0) > 1000
        assert (rep_data["page_count"] or 0) >= 2
        generated_ids.append(rep_data["id"])

        dl_resp = client.get(f"/api/v1/cases/{case_id}/reports/{rep_data['id']}/download")
        assert dl_resp.status_code == 200
        assert dl_resp.headers["content-type"] == "application/pdf"
        assert dl_resp.headers["x-content-type-options"] == "nosniff"
        assert dl_resp.content.startswith(b"%PDF-")

        with pdfplumber.open(io.BytesIO(dl_resp.content)) as parsed:
            assert len(parsed.pages) == rep_data["page_count"]
            extracted = "\n".join(page.extract_text() or "" for page in parsed.pages)
            assert "Table of Contents" in extracted
            assert "Not legal advice" in extracted
            assert "Disclaimer:" in extracted
            if lang == "hi":
                assert "अनुच्छेद 21" in extracted

    list_resp = client.get(f"/api/v1/cases/{case_id}/reports")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == len(ReportType)

    # Strict cross-user isolation: User B must get 403 everywhere
    client.cookies.clear()
    u2_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="advocate.reports.b@example.org"
    )
    assert client.get(f"/api/v1/cases/{case_id}/reports").status_code == 403
    assert (
        client.post(
            f"/api/v1/cases/{case_id}/reports",
            json={"report_type": ReportType.LEGAL_STRATEGY.value, "language": "en"},
            headers=u2_headers,
        ).status_code
        == 403
    )
    assert (
        client.get(f"/api/v1/cases/{case_id}/reports/{generated_ids[0]}/download").status_code
        == 403
    )

    # Unauthenticated caller -> 401
    client.cookies.clear()
    assert client.get(f"/api/v1/cases/{case_id}/reports").status_code == 401


def test_async_celery_report_enqueue_and_task_execution(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """When INGESTION_RUN_SYNC=False, POST enqueues Celery task and task finishes PDF cleanly."""
    u_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="async.reports@example.org"
    )
    create_resp = client.post(
        "/api/v1/cases",
        json={"title": "Async PDF Queue Check", "category": "civil", "user_role": "plaintiff"},
        headers=u_headers,
    )
    assert create_resp.status_code == 201, create_resp.text
    case_id = create_resp.json()["case"]["id"]
    owner_id = create_resp.json()["case"]["owner_id"]

    dispatched: list[tuple[str, str]] = []
    monkeypatch.setattr(
        reports_service.generate_case_pdf_task,
        "delay",
        lambda rep_id, own_id: dispatched.append((rep_id, own_id)),
    )

    base_settings = get_settings()
    async_settings = base_settings.model_copy(update={"INGESTION_RUN_SYNC": False})
    client.app.dependency_overrides[get_settings] = lambda: async_settings  # type: ignore[attr-defined]

    rep_resp = client.post(
        f"/api/v1/cases/{case_id}/reports",
        json={"report_type": ReportType.ADVOCATE_PREPARATION.value, "language": "en"},
        headers=u_headers,
    )
    assert rep_resp.status_code == 201, rep_resp.text
    rep_id = rep_resp.json()["id"]
    assert rep_resp.json()["status"] == ReportStatus.QUEUED.value
    assert dispatched == [(rep_id, owner_id)]

    # Downloading before Celery finishes returns 409 report_not_ready
    early_dl = client.get(f"/api/v1/cases/{case_id}/reports/{rep_id}/download")
    assert early_dl.status_code == 409

    # Run Celery task handler against same test engine & overridden object storage
    storage = client.app.dependency_overrides[get_object_storage]()  # type: ignore[attr-defined]
    engine = test_db_session.get_bind()
    session_factory = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    monkeypatch.setattr(reports_service, "get_session_factory", lambda: session_factory)
    monkeypatch.setattr(reports_service, "get_object_storage", lambda: storage)

    task_result = reports_service.generate_case_pdf_task(rep_id, owner_id)
    assert task_result == "completed"

    test_db_session.expire_all()
    row = test_db_session.get(CaseReport, uuid.UUID(rep_id))
    assert row is not None
    assert row.status == ReportStatus.COMPLETED.value

    ready_dl = client.get(f"/api/v1/cases/{case_id}/reports/{rep_id}/download")
    assert ready_dl.status_code == 200
    assert ready_dl.content.startswith(b"%PDF-")

    client.app.dependency_overrides.pop(get_settings, None)  # type: ignore[attr-defined]
