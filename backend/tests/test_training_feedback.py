"""Tests for opt-in PII-redacted training feedback and statutory-section hallucination guard."""

import json

from app.assistant.feedback import redact_pii
from app.assistant.models import AnswerVerificationStatus, ChatMessage, ChatRole, ChatSession
from app.assistant.verifier import verify_and_assemble_answer
from app.auth.email_service import DevOutboxEmailAdapter
from app.rag.models import Chunk
from app.rag.query_understanding import analyze_query
from app.rag.retriever import RetrievalHit, RetrievalOutcome
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from tests.test_retrieval_benchmark import (
    _login_admin,
    _seed_benchmark_corpus,
    _signup_verify_and_login_user,
)


def test_redact_pii_masks_identifiers_and_secrets() -> None:
    raw = (
        "Email raj@example.com, phone +91 9876543210, Aadhaar 1234 5678 9012, "
        "PAN ABCDE1234F, Acct 12345678901234, token ghp_1234567890abcdef123456."
    )
    out = redact_pii(raw)
    assert "raj@example.com" not in out
    assert "9876543210" not in out
    assert "1234 5678 9012" not in out
    assert "ABCDE1234F" not in out
    assert "12345678901234" not in out
    assert "ghp_" not in out
    assert "[EMAIL_REDACTED]" in out
    assert "[PHONE_REDACTED]" in out
    assert "[PAN_REDACTED]" in out
    assert "[SECRET_REDACTED]" in out


def test_training_feedback_requires_explicit_consent_and_admin_export(
    client: TestClient,
    test_db_session: Session,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    user_headers = _signup_verify_and_login_user(
        client, dev_email_outbox, email="client@example.com"
    )
    me = client.get("/api/v1/auth/me", headers=user_headers).json()["user"]
    import uuid

    uid = uuid.UUID(me["id"])
    sess = ChatSession(
        owner_id=uid,
        title="Maintenance test",
        prompt_version="v1",
        model_name="bharatlaw-legal-v3",
    )
    test_db_session.add(sess)
    test_db_session.flush()
    u_msg = ChatMessage(
        session_id=sess.id,
        owner_id=uid,
        role=ChatRole.USER.value,
        content="Call me at 9876543210 about my maintenance case.",
        verification_status=AnswerVerificationStatus.USER_QUERY.value,
    )
    a_msg = ChatMessage(
        session_id=sess.id,
        owner_id=uid,
        role=ChatRole.ASSISTANT.value,
        content="Verified maintenance overview for email test@bar.in.",
        verification_status=AnswerVerificationStatus.VERIFIED.value,
    )
    test_db_session.add_all([u_msg, a_msg])
    test_db_session.commit()

    # Consent OFF: text MUST NOT be stored
    r1 = client.post(
        "/api/v1/assistant/feedback",
        json={"message_id": str(a_msg.id), "rating": "down", "training_consent": False},
        headers=user_headers,
    )
    assert r1.status_code == 201
    assert r1.json()["training_consent"] is False

    # Consent ON: text IS stored PII-redacted
    r2 = client.post(
        "/api/v1/assistant/feedback",
        json={
            "message_id": str(a_msg.id),
            "rating": "down",
            "training_consent": True,
            "correction_note": "Missed DV Act s.20; contact 9876543210",
            "domain_tag": "family_maintenance",
        },
        headers=user_headers,
    )
    assert r2.status_code == 201
    assert r2.json()["training_consent"] is True

    # Non-admin blocked from export
    denied = client.get("/api/v1/admin/training-feedback/export", headers=user_headers)
    assert denied.status_code == 403

    # Admin export returns ONLY consented, redacted rows
    admin_headers = _login_admin(client, test_db_session)
    exported = client.get("/api/v1/admin/training-feedback/export", headers=admin_headers)
    assert exported.status_code == 200
    lines = [json.loads(ln) for ln in exported.text.splitlines() if ln.strip()]
    assert len(lines) == 1
    assert "[PHONE_REDACTED]" in lines[0]["question_redacted"]
    assert "[EMAIL_REDACTED]" in lines[0]["answer_redacted"]
    assert "9876543210" not in exported.text
    assert "test@bar.in" not in exported.text


def test_verifier_flags_unverified_statutory_section_reference(
    client: TestClient,
    test_db_session: Session,
) -> None:
    admin_headers = _login_admin(client, test_db_session)
    docs = _seed_benchmark_corpus(test_db_session)
    first_doc = next(iter(docs.values()))
    resp = client.post(f"/api/v1/admin/documents/{first_doc.id}/reindex", headers=admin_headers)
    assert resp.status_code == 200

    chunk = test_db_session.execute(
        select(Chunk).where(Chunk.document_id == first_doc.id).limit(1)
    ).scalar_one()
    snippet = " ".join(chunk.text.split()[:6])
    hit = RetrievalHit(
        chunk_id=chunk.id,
        document_id=first_doc.id,
        title=first_doc.title,
        source_type=first_doc.doc_type,
        authority_level=first_doc.authority_level,
        court_level=None,
        state=None,
        heading_path=chunk.heading_path,
        provision_number=None,
        page_from=1,
        page_to=1,
        para_from=None,
        para_to=None,
        effective_from=None,
        effective_to=None,
        decision_date=None,
        text=chunk.text,
        score=4.0,
        match_sources=["exact"],
        source_url=None,
        status=first_doc.status,
        citation_label="Primary",
    )
    raw = json.dumps(
        {
            "abstained": False,
            "direct_answer": (
                "Under Section 56(2)(b) of the Banking Regulation Act liability shifts."
            ),
            "applicable_provisions": "None extra.",
            "relevant_judgments": "None.",
            "current_legal_position": "See above.",
            "secondary_commentary": "None.",
            "limitations": "Research aid only.",
            "citations": [
                {"chunk_id": str(chunk.id), "quoted_text": snippet, "claim_summary": "Source"}
            ],
        }
    )
    outcome = verify_and_assemble_answer(
        test_db_session,
        raw_llm_output=raw,
        retrieval_outcome=RetrievalOutcome(
            analysis=analyze_query("bank fraud liability"), hits=[hit], warnings=[]
        ),
    )
    assert outcome.verification_status == "partial_unverified_stripped"
    assert any("s.56(2)(b)" in w for w in outcome.warnings)
