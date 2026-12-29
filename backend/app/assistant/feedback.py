"""DPDP-safe, opt-in PII-redacted feedback collection for future model training (DPO/SFT)."""

from __future__ import annotations

import json
import re
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.assistant.models import ChatMessage, ChatSession, TrainingFeedback
from app.core.errors import AppError

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?91[\s\-]?)?\b[6-9]\d{4}[\s\-]?\d{5}\b")
_AADHAAR_RE = re.compile(r"\b\d{4}[\s\-]\d{4}[\s\-]\d{4}\b|\b\d{12}\b")
_PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
_FIR_RE = re.compile(
    r"\b(?:F\.?\s?I\.?\s?R\.?|Crime)\s*(?:No\.?|Number|#)\s*[:\-]?\s*[A-Za-z0-9/\-]{2,24}\b",
    re.IGNORECASE,
)
_DOB_RE = re.compile(
    r"\b(?:DOB|D\.O\.B\.?|Date\s+of\s+Birth|born\s+on)\s*[:\-]?\s*"
    r"(?:\d{1,2}[/\-.]\d{1,2}[/\-.]\d{2,4}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b",
    re.IGNORECASE,
)
_ADDRESS_LABELED_RE = re.compile(
    r"\b(?:Address|Residential\s+Address|R/o|residing\s+at)\s*[:\-]?\s*"
    r"(?:[^\n.;]|\.(?!\s+[A-Z])){6,120}\.?",
    re.IGNORECASE,
)
_PINCODE_RE = re.compile(r"\b(?:PIN(?:\s*Code)?\s*[:\-]?\s*)?[1-8]\d{5}\b", re.IGNORECASE)
_NAME_LABELED_RE = re.compile(
    r"\b(?:Name|Petitioner|Respondent|Accused|Complainant|Client|Applicant)\s*[:\-]\s*"
    r"[A-Z][A-Za-z.]+(?:\s+[A-Z][A-Za-z.]+){0,3}",
)
_SALUTED_NAME_RE = re.compile(
    r"\b(?:Mr\.?|Mrs\.?|Ms\.?|Shri|Smt\.?|Dr\.?|S/o|D/o|W/o)\s+"
    r"[A-Z][A-Za-z.]+(?:\s+[A-Z][A-Za-z.]+){0,2}",
)
_ACCT_RE = re.compile(r"\b\d{11,18}\b")
_SECRET_RE = re.compile(
    r"(?:\bghp_[A-Za-z0-9]{12,}\b|\bAIza[0-9A-Za-z_\-]{20,}\b|\bAKIA[0-9A-Z]{16}\b|"
    r"postgres(?:ql)?://[^\s\"']+)",
    re.IGNORECASE,
)


def redact_pii(text: str) -> str:
    """Mask common personal identifiers and secrets before storing opted-in feedback."""
    cleaned = _SECRET_RE.sub("[SECRET_REDACTED]", text)
    cleaned = _EMAIL_RE.sub("[EMAIL_REDACTED]", cleaned)
    cleaned = _PAN_RE.sub("[PAN_REDACTED]", cleaned)
    cleaned = _AADHAAR_RE.sub("[AADHAAR_REDACTED]", cleaned)
    cleaned = _FIR_RE.sub("[FIR_REDACTED]", cleaned)
    cleaned = _DOB_RE.sub("[DOB_REDACTED]", cleaned)
    cleaned = _ADDRESS_LABELED_RE.sub("[ADDRESS_REDACTED]", cleaned)
    cleaned = _NAME_LABELED_RE.sub("[NAME_REDACTED]", cleaned)
    cleaned = _SALUTED_NAME_RE.sub("[NAME_REDACTED]", cleaned)
    cleaned = _PHONE_RE.sub("[PHONE_REDACTED]", cleaned)
    cleaned = _PINCODE_RE.sub("[PIN_REDACTED]", cleaned)
    cleaned = _ACCT_RE.sub("[NUMBER_REDACTED]", cleaned)
    return cleaned.strip()[:6000]


def save_training_feedback(
    db: Session,
    *,
    owner_id: uuid.UUID,
    message_id: uuid.UUID,
    rating: str,
    training_consent: bool,
    correction_note: str | None = None,
    domain_tag: str | None = None,
) -> TrainingFeedback:
    """Record explicit per-message feedback; stores text ONLY when training_consent is True."""
    if rating not in ("up", "down"):
        raise AppError(
            code="invalid_rating",
            message="Rating must be 'up' or 'down'.",
            status_code=422,
        )

    msg = db.execute(
        select(ChatMessage).where(ChatMessage.id == message_id, ChatMessage.owner_id == owner_id)
    ).scalar_one_or_none()
    if msg is None:
        raise AppError(
            code="message_not_found",
            message="Chat message not found or not owned by this account.",
            status_code=404,
        )

    session = db.execute(
        select(ChatSession).where(
            ChatSession.id == msg.session_id, ChatSession.owner_id == owner_id
        )
    ).scalar_one_or_none()
    if session is None:
        raise AppError(code="session_not_found", message="Chat session not found.", status_code=404)

    # Find the preceding user turn in the same session if consented
    prev_user = db.execute(
        select(ChatMessage)
        .where(
            ChatMessage.session_id == session.id,
            ChatMessage.owner_id == owner_id,
            ChatMessage.role == "user",
            ChatMessage.created_at <= msg.created_at,
        )
        .order_by(ChatMessage.created_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    if training_consent:
        q_redacted = redact_pii(prev_user.content if prev_user else "")
        a_redacted = redact_pii(msg.content)
        note_redacted = redact_pii(correction_note) if correction_note else None
    else:
        q_redacted = "[NOT_STORED_NO_CONSENT]"
        a_redacted = "[NOT_STORED_NO_CONSENT]"
        note_redacted = None

    row = TrainingFeedback(
        owner_id=owner_id,
        message_id=msg.id,
        rating=rating,
        training_consent=training_consent,
        model_name=session.model_name,
        prompt_version=session.prompt_version,
        question_redacted=q_redacted,
        answer_redacted=a_redacted,
        correction_note_redacted=note_redacted,
        domain_tag=(domain_tag or "").strip()[:64] or None,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def export_consented_feedback_jsonl(db: Session, *, limit: int = 2000) -> str:
    """Export strictly consented, PII-redacted feedback rows as JSONL for future training."""
    rows = (
        db.execute(
            select(TrainingFeedback)
            .where(TrainingFeedback.training_consent.is_(True))
            .order_by(TrainingFeedback.created_at.desc())
            .limit(max(1, min(limit, 10000)))
        )
        .scalars()
        .all()
    )
    lines = [
        json.dumps(
            {
                "id": str(r.id),
                "rating": r.rating,
                "model_name": r.model_name,
                "prompt_version": r.prompt_version,
                "domain_tag": r.domain_tag,
                "question_redacted": r.question_redacted,
                "answer_redacted": r.answer_redacted,
                "correction_note_redacted": r.correction_note_redacted,
                "created_at": r.created_at.isoformat(),
            },
            ensure_ascii=False,
        )
        for r in rows
    ]
    return "\n".join(lines) + ("\n" if lines else "")
