"""DPDP Act 2023 compliance services: privacy inventory, user data export, and account erasure."""

import hashlib
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.assistant.models import ChatMessage, ChatSession
from app.auth.audit import record_audit_log
from app.auth.models import AuditLog, AuthToken, User, UserRole, UserSession, UserStatus
from app.auth.security import verify_password
from app.case_intelligence.models import (
    CaseExposureAssessment,
    CaseStrategyAssessment,
    SimilarCaseResult,
)
from app.cases.models import (
    CaseAnalysis,
    CaseDocument,
    CaseEvent,
    CaseEvidence,
    CaseFact,
    CaseIssue,
    CaseParty,
    CaseWorkspace,
)
from app.cases.service import apply_postgresql_rls_user
from app.core.adapters import ObjectStorage
from app.core.errors import AppError
from app.core.metrics import record_dpdp_event
from app.reports.models import CaseReport
from app.schemas.auth import DpdpExportResponse, DpdpPrivacySummaryResponse, UserPublic

DPDP_ERASE_CONFIRM_PHRASE = "ERASE MY DATA"


def build_privacy_summary(db: Session, *, user: User) -> DpdpPrivacySummaryResponse:
    """Count strictly owner-isolated records held for the authenticated account."""
    apply_postgresql_rls_user(db, user.id)
    cases_count = int(
        db.execute(
            select(func.count(CaseWorkspace.id)).where(CaseWorkspace.owner_id == user.id)
        ).scalar_one()
    )
    case_documents_count = int(
        db.execute(
            select(func.count(CaseDocument.id)).where(CaseDocument.owner_id == user.id)
        ).scalar_one()
    )
    case_reports_count = int(
        db.execute(
            select(func.count(CaseReport.id)).where(CaseReport.owner_id == user.id)
        ).scalar_one()
    )
    chat_sessions_count = int(
        db.execute(
            select(func.count(ChatSession.id)).where(ChatSession.owner_id == user.id)
        ).scalar_one()
    )
    chat_messages_count = int(
        db.execute(
            select(func.count(ChatMessage.id)).where(ChatMessage.owner_id == user.id)
        ).scalar_one()
    )
    audit_events_count = int(
        db.execute(select(func.count(AuditLog.id)).where(AuditLog.actor_id == user.id)).scalar_one()
    )
    return DpdpPrivacySummaryResponse(
        user_id=user.id,
        email=user.email,
        online_notice_accepted_at=user.accepted_online_notice_at,
        cases_count=cases_count,
        case_documents_count=case_documents_count,
        case_reports_count=case_reports_count,
        chat_sessions_count=chat_sessions_count,
        chat_messages_count=chat_messages_count,
        audit_events_count=audit_events_count,
        retention_policy_summary=(
            "Private case documents, reports, and chat history stay isolated under your owner_id "
            "and may be exported or permanently erased at any time (subject to statutory legal "
            "retention notices where applicable)."
        ),
    )


def build_dpdp_export(
    db: Session,
    *,
    user: User,
    request_id: str = "unknown",
) -> DpdpExportResponse:
    """Assemble owner-scoped DPDP portability JSON excluding credentials and TOTP secrets."""
    apply_postgresql_rls_user(db, user.id)
    summary = build_privacy_summary(db, user=user)

    cases = list(
        db.execute(
            select(CaseWorkspace)
            .where(CaseWorkspace.owner_id == user.id)
            .order_by(CaseWorkspace.created_at.asc())
        )
        .scalars()
        .all()
    )
    exported_cases: list[dict[str, Any]] = []
    for case in cases:
        docs = list(
            db.execute(
                select(CaseDocument).where(
                    CaseDocument.case_id == case.id,
                    CaseDocument.owner_id == user.id,
                )
            )
            .scalars()
            .all()
        )
        reports = list(
            db.execute(
                select(CaseReport).where(
                    CaseReport.case_id == case.id,
                    CaseReport.owner_id == user.id,
                )
            )
            .scalars()
            .all()
        )
        exported_cases.append(
            {
                "id": str(case.id),
                "title": case.title,
                "category": case.category,
                "user_role": case.user_role,
                "court_name": case.court_name,
                "state": case.state,
                "incident_date": case.incident_date.isoformat() if case.incident_date else None,
                "created_at": case.created_at.isoformat(),
                "documents": [
                    {
                        "id": str(d.id),
                        "title": d.title,
                        "case_doc_type": d.case_doc_type,
                        "original_filename": d.original_filename,
                        "sha256": d.sha256,
                        "created_at": d.created_at.isoformat(),
                    }
                    for d in docs
                ],
                "reports": [
                    {
                        "id": str(r.id),
                        "report_type": r.report_type,
                        "title": r.title,
                        "status": r.status,
                        "sha256": r.sha256,
                        "created_at": r.created_at.isoformat(),
                    }
                    for r in reports
                ],
            }
        )

    chat_sessions = list(
        db.execute(
            select(ChatSession)
            .where(ChatSession.owner_id == user.id)
            .order_by(ChatSession.created_at.asc())
        )
        .scalars()
        .all()
    )
    exported_chats: list[dict[str, Any]] = []
    for session in chat_sessions:
        msgs = list(
            db.execute(
                select(ChatMessage)
                .where(
                    ChatMessage.session_id == session.id,
                    ChatMessage.owner_id == user.id,
                )
                .order_by(ChatMessage.created_at.asc())
            )
            .scalars()
            .all()
        )
        exported_chats.append(
            {
                "id": str(session.id),
                "title": session.title,
                "language": session.language,
                "created_at": session.created_at.isoformat(),
                "messages": [
                    {
                        "role": m.role,
                        "content": m.content,
                        "created_at": m.created_at.isoformat(),
                    }
                    for m in msgs
                ],
            }
        )

    record_audit_log(
        db,
        actor_id=user.id,
        action="dpdp.data_exported",
        entity="user",
        entity_id=str(user.id),
        after={"cases_count": len(exported_cases), "chats_count": len(exported_chats)},
        request_id=request_id,
    )
    db.commit()
    record_dpdp_event("export")

    return DpdpExportResponse(
        exported_at=datetime.now(UTC),
        account=UserPublic.model_validate(user),
        online_notice_accepted_at=user.accepted_online_notice_at,
        privacy_summary=summary,
        cases=exported_cases,
        chat_sessions=exported_chats,
        disclosures=[
            "Password hashes and TOTP secrets are excluded for security.",
            (
                "Public corpus entries are separate shared records and are excluded "
                "from private export."
            ),
        ],
    )


def erase_user_account(
    db: Session,
    *,
    user: User,
    password: str,
    confirm_phrase: str,
    storage: ObjectStorage,
    request_id: str = "unknown",
) -> None:
    """Permanently erase account, private cases, chat logs, sessions & stored files."""
    if not verify_password(user.password_hash, password):
        raise AppError(
            code="invalid_credentials",
            message="Current password is incorrect.",
            status_code=401,
        )
    if confirm_phrase.strip() != DPDP_ERASE_CONFIRM_PHRASE:
        raise AppError(
            code="confirm_phrase_mismatch",
            message=f'Type exact confirmation phrase "{DPDP_ERASE_CONFIRM_PHRASE}" to erase data.',
            status_code=400,
        )
    if user.role == UserRole.SUPER_ADMIN.value:
        active_supers = int(
            db.execute(
                select(func.count(User.id)).where(
                    User.role == UserRole.SUPER_ADMIN.value,
                    User.status == UserStatus.ACTIVE.value,
                    User.id != user.id,
                )
            ).scalar_one()
        )
        if active_supers == 0:
            raise AppError(
                code="last_super_admin",
                message="Cannot erase the sole remaining active super_admin account.",
                status_code=409,
            )

    apply_postgresql_rls_user(db, user.id)
    user_id: uuid.UUID = user.id

    doc_keys = list(
        db.execute(select(CaseDocument.file_key).where(CaseDocument.owner_id == user_id))
        .scalars()
        .all()
    )
    report_keys = [
        key
        for key in db.execute(select(CaseReport.file_key).where(CaseReport.owner_id == user_id))
        .scalars()
        .all()
        if key
    ]

    # Explicit bottom-up deletion guarantees cleanup on both PostgreSQL and SQLite
    db.execute(delete(CaseReport).where(CaseReport.owner_id == user_id))
    db.execute(delete(SimilarCaseResult).where(SimilarCaseResult.owner_id == user_id))
    db.execute(delete(CaseStrategyAssessment).where(CaseStrategyAssessment.owner_id == user_id))
    db.execute(delete(CaseExposureAssessment).where(CaseExposureAssessment.owner_id == user_id))
    db.execute(delete(CaseAnalysis).where(CaseAnalysis.owner_id == user_id))
    db.execute(delete(CaseFact).where(CaseFact.owner_id == user_id))
    db.execute(delete(CaseIssue).where(CaseIssue.owner_id == user_id))
    db.execute(delete(CaseEvent).where(CaseEvent.owner_id == user_id))
    db.execute(delete(CaseEvidence).where(CaseEvidence.owner_id == user_id))
    db.execute(delete(CaseParty).where(CaseParty.owner_id == user_id))
    db.execute(delete(CaseDocument).where(CaseDocument.owner_id == user_id))
    db.execute(delete(CaseWorkspace).where(CaseWorkspace.owner_id == user_id))

    db.execute(delete(ChatMessage).where(ChatMessage.owner_id == user_id))
    db.execute(delete(ChatSession).where(ChatSession.owner_id == user_id))
    db.execute(delete(AuthToken).where(AuthToken.user_id == user_id))
    db.execute(delete(UserSession).where(UserSession.user_id == user_id))

    erased_digest = hashlib.sha256(str(user_id).encode("utf-8")).hexdigest()[:16]
    db.execute(delete(User).where(User.id == user_id))

    record_audit_log(
        db,
        actor_id=None,
        action="dpdp.account_erased",
        entity="user",
        entity_id=None,
        after={
            "erased_account_digest": erased_digest,
            "files_removed": len(doc_keys) + len(report_keys),
        },
        request_id=request_id,
    )
    db.commit()

    for key in [*doc_keys, *report_keys]:
        storage.delete_object(key)

    record_dpdp_event("erasure")
