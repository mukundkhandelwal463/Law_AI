"""Owner-isolated private case workspace operations with PostgreSQL RLS hooks."""

import uuid
from datetime import date

from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.cases.analyzer import analyze_case_workspace
from app.cases.models import (
    CaseAnalysis,
    CaseCategory,
    CaseDocType,
    CaseDocument,
    CaseEvent,
    CaseEvidence,
    CaseFact,
    CaseIssue,
    CaseParty,
    CaseWorkspace,
    EvidenceStatus,
    FactCategory,
    TimelineVerificationStatus,
)
from app.core.adapters import ObjectStorage
from app.core.config import Settings
from app.core.errors import AppError
from app.ingestion.extract import extract_document_content
from app.ingestion.ocr import OCREngine
from app.ingestion.validation import validate_upload_bytes


def apply_postgresql_rls_user(db: Session, owner_id: uuid.UUID) -> None:
    """Bind current user ID to session-local PostgreSQL setting for RLS defense-in-depth."""
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT set_config('app.current_user_id', :uid, true)"),
            {"uid": str(owner_id)},
        )


def get_owned_case(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    load_children: bool = True,
) -> CaseWorkspace:
    """Load case workspace strictly owned by owner_id; raise 403 for cross-owner access."""
    apply_postgresql_rls_user(db, owner_id)
    stmt = select(CaseWorkspace).where(CaseWorkspace.id == case_id)
    if load_children:
        stmt = stmt.options(
            joinedload(CaseWorkspace.parties),
            joinedload(CaseWorkspace.documents),
            joinedload(CaseWorkspace.facts),
            joinedload(CaseWorkspace.issues),
            joinedload(CaseWorkspace.events),
            joinedload(CaseWorkspace.evidence_items),
            joinedload(CaseWorkspace.analyses),
        )
    case = db.execute(stmt).unique().scalar_one_or_none()
    if case is None:
        raise AppError(code="case_not_found", message="Case workspace not found.", status_code=404)
    if case.owner_id != owner_id:
        raise AppError(
            code="forbidden_case_access",
            message="You do not have permission to access this private case workspace.",
            status_code=403,
        )
    return case


def list_owned_cases(
    db: Session,
    *,
    owner_id: uuid.UUID,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[CaseWorkspace], int]:
    """List private cases belonging exclusively to owner_id."""
    apply_postgresql_rls_user(db, owner_id)
    total = int(
        db.execute(
            select(func.count())
            .select_from(CaseWorkspace)
            .where(CaseWorkspace.owner_id == owner_id)
        ).scalar_one()
    )
    items = (
        db.execute(
            select(CaseWorkspace)
            .where(CaseWorkspace.owner_id == owner_id)
            .order_by(CaseWorkspace.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return list(items), total


def create_case_workspace(
    db: Session,
    *,
    owner_id: uuid.UUID,
    title: str,
    category: CaseCategory,
    user_role: str,
    court_name: str | None = None,
    state: str | None = None,
    case_number: str | None = None,
    current_stage: str | None = None,
    incident_date: date | None = None,
    filing_date: date | None = None,
    summary: str | None = None,
    relief_sought: str | None = None,
    opposing_party: str | None = None,
    request_id: str = "unknown",
) -> CaseWorkspace:
    """Create a private case workspace isolated under owner_id."""
    apply_postgresql_rls_user(db, owner_id)
    case = CaseWorkspace(
        owner_id=owner_id,
        title=title.strip(),
        category=category.value,
        user_role=user_role.strip() or "petitioner",
        court_name=court_name.strip() if court_name else None,
        state=state.strip() if state else None,
        case_number=case_number.strip() if case_number else None,
        current_stage=current_stage.strip() if current_stage else None,
        incident_date=incident_date,
        filing_date=filing_date,
        summary=summary.strip() if summary else None,
        relief_sought=relief_sought.strip() if relief_sought else None,
        status="active",
    )
    db.add(case)
    db.flush()

    db.add(
        CaseParty(
            owner_id=owner_id,
            case_id=case.id,
            name="Primary Client / User Side",
            role=user_role.strip() or "petitioner",
        )
    )
    if opposing_party and opposing_party.strip():
        db.add(
            CaseParty(
                owner_id=owner_id,
                case_id=case.id,
                name=opposing_party.strip(),
                role="opposing_party",
            )
        )

    record_audit_log(
        db,
        actor_id=owner_id,
        action="case.created",
        entity="case",
        entity_id=str(case.id),
        after={"category": case.category, "has_incident_date": incident_date is not None},
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    return get_owned_case(db, case_id=case.id, owner_id=owner_id)


def update_case_workspace(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    title: str | None = None,
    court_name: str | None = None,
    state: str | None = None,
    case_number: str | None = None,
    current_stage: str | None = None,
    incident_date: date | None = None,
    filing_date: date | None = None,
    summary: str | None = None,
    relief_sought: str | None = None,
    request_id: str = "unknown",
) -> CaseWorkspace:
    """Update owner's case metadata without altering confidential logs."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    if title is not None and title.strip():
        case.title = title.strip()
    if court_name is not None:
        case.court_name = court_name.strip() or None
    if state is not None:
        case.state = state.strip() or None
    if case_number is not None:
        case.case_number = case_number.strip() or None
    if current_stage is not None:
        case.current_stage = current_stage.strip() or None
    if incident_date is not None:
        case.incident_date = incident_date
    if filing_date is not None:
        case.filing_date = filing_date
    if summary is not None:
        case.summary = summary.strip() or None
    if relief_sought is not None:
        case.relief_sought = relief_sought.strip() or None

    record_audit_log(
        db,
        actor_id=owner_id,
        action="case.updated",
        entity="case",
        entity_id=str(case.id),
        after={"status": case.status},
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    return get_owned_case(db, case_id=case.id, owner_id=owner_id)


def upload_case_document(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    storage: ObjectStorage,
    ocr_engine: OCREngine,
    settings: Settings,
    case_doc_type: CaseDocType,
    title: str,
    filename: str,
    file_bytes: bytes,
    document_date: date | None = None,
    source_label: str | None = None,
    request_id: str = "unknown",
) -> CaseDocument:
    """Validate & store private case evidence strictly inside isolated owner/case prefix."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)

    validated = validate_upload_bytes(
        filename=filename,
        data=file_bytes,
        max_bytes=settings.MAX_INGESTION_FILE_BYTES,
        allow_images=True,
    )

    existing_in_case = db.execute(
        select(CaseDocument).where(
            CaseDocument.case_id == case.id,
            CaseDocument.owner_id == owner_id,
            CaseDocument.sha256 == validated.sha256,
        )
    ).scalar_one_or_none()
    if existing_in_case is not None:
        raise AppError(
            code="duplicate_case_document",
            message="Identical document has already been uploaded to this case workspace.",
            status_code=409,
        )

    doc_id = uuid.uuid4()
    file_key = f"private/cases/{owner_id}/{case.id}/{doc_id}/{validated.safe_filename}"
    storage.put_bytes(file_key, file_bytes, validated.mime_type)

    extraction = extract_document_content(
        data=file_bytes,
        mime_type=validated.mime_type,
        language="en",
        ocr_confidence_threshold=settings.OCR_CONFIDENCE_THRESHOLD,
        ocr_engine=ocr_engine,
    )

    doc = CaseDocument(
        id=doc_id,
        owner_id=owner_id,
        case_id=case.id,
        case_doc_type=case_doc_type.value,
        title=title.strip(),
        original_filename=validated.safe_filename,
        mime_type=validated.mime_type,
        file_size_bytes=validated.size_bytes,
        file_key=file_key,
        sha256=validated.sha256,
        extracted_text=extraction.text,
        page_count=extraction.page_count,
        ocr_used=extraction.ocr_used,
        ocr_confidence=extraction.ocr_confidence,
        extraction_warnings=extraction.warnings,
        document_date=document_date,
        source_label=source_label.strip() if source_label else None,
    )
    db.add(doc)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        storage.delete_object(file_key)
        raise AppError(
            code="duplicate_case_document",
            message="Duplicate case document rejected.",
            status_code=409,
        ) from exc

    record_audit_log(
        db,
        actor_id=owner_id,
        action="case.document_uploaded",
        entity="case_document",
        entity_id=str(doc.id),
        after={
            "case_id": str(case.id),
            "case_doc_type": doc.case_doc_type,
            "size_bytes": doc.file_size_bytes,
            "ocr_used": doc.ocr_used,
        },
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    db.refresh(doc)
    return doc


def get_owned_case_document_bytes(
    db: Session,
    *,
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    owner_id: uuid.UUID,
    storage: ObjectStorage,
) -> tuple[CaseDocument, bytes]:
    """Download private case file strictly enforcing owner_id match."""
    get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    doc = db.execute(
        select(CaseDocument).where(
            CaseDocument.id == document_id,
            CaseDocument.case_id == case_id,
            CaseDocument.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if doc is None:
        raise AppError(
            code="case_document_not_found",
            message="Case document not found.",
            status_code=404,
        )
    return doc, storage.get_bytes(doc.file_key)


def run_case_analysis(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    request_id: str = "unknown",
) -> CaseWorkspace:
    """Analyze owned case documents preserving user-verified facts and provenance."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=True)
    result = analyze_case_workspace(case, list(case.documents))

    # Preserve facts manually verified or edited by the user; rebuild unverified automated facts
    db.execute(
        delete(CaseFact).where(
            CaseFact.case_id == case.id,
            CaseFact.owner_id == owner_id,
            CaseFact.verified_by_user.is_(False),
        )
    )
    db.execute(
        delete(CaseIssue).where(CaseIssue.case_id == case.id, CaseIssue.owner_id == owner_id)
    )
    db.execute(
        delete(CaseEvent).where(
            CaseEvent.case_id == case.id,
            CaseEvent.owner_id == owner_id,
        )
    )
    db.execute(
        delete(CaseEvidence).where(
            CaseEvidence.case_id == case.id,
            CaseEvidence.owner_id == owner_id,
        )
    )

    for fd in result.facts:
        db.add(
            CaseFact(
                owner_id=owner_id,
                case_id=case.id,
                source_document_id=fd.source_document_id,
                page_number=fd.page_number,
                fact_category=fd.fact_category,
                fact_text=fd.fact_text,
                source_quote=fd.source_quote,
                verified_by_user=False,
            )
        )

    for iss in result.issues:
        db.add(
            CaseIssue(
                owner_id=owner_id,
                case_id=case.id,
                source_document_id=iss.source_document_id,
                issue_type=iss.issue_type,
                title=iss.title,
                description=iss.description,
                applicable_provisions=iss.applicable_provisions,
                missing_facts=iss.missing_facts,
                severity=iss.severity,
            )
        )

    for ev in result.events:
        db.add(
            CaseEvent(
                owner_id=owner_id,
                case_id=case.id,
                source_document_id=ev.source_document_id,
                page_number=ev.page_number,
                event_date=ev.event_date,
                date_label=ev.date_label,
                event_type=ev.event_type,
                title=ev.title,
                description=ev.description,
                verification_status=ev.verification_status,
            )
        )

    for evi in result.evidence:
        db.add(
            CaseEvidence(
                owner_id=owner_id,
                case_id=case.id,
                case_document_id=evi.case_document_id,
                title=evi.title,
                evidence_type=evi.evidence_type,
                document_date=evi.document_date,
                source_party=evi.source_party,
                relevant_pages=evi.relevant_pages,
                legal_issue_supported=evi.legal_issue_supported,
                evidence_status=evi.evidence_status,
                notes=evi.notes,
            )
        )

    db.add(
        CaseAnalysis(
            owner_id=owner_id,
            case_id=case.id,
            status=result.status,
            criminal_regime=result.criminal_regime,
            applicable_codes_json=result.applicable_codes,
            claims_json=result.claims,
            defences_json=result.defences,
            relief_requested_json=result.relief_requested,
            missing_information_json=result.missing_information,
            summary_text=result.summary_text,
            analysis_warnings_json=result.warnings,
        )
    )

    record_audit_log(
        db,
        actor_id=owner_id,
        action="case.analysed",
        entity="case",
        entity_id=str(case.id),
        after={
            "status": result.status,
            "facts_count": len(result.facts),
            "issues_count": len(result.issues),
            "events_count": len(result.events),
        },
        request_id=request_id,
    )
    db.commit()
    db.expire_all()
    return get_owned_case(db, case_id=case.id, owner_id=owner_id)


def update_owned_fact(
    db: Session,
    *,
    case_id: uuid.UUID,
    fact_id: uuid.UUID,
    owner_id: uuid.UUID,
    fact_category: FactCategory | None = None,
    fact_text: str | None = None,
    verified_by_user: bool | None = None,
    user_note: str | None = None,
) -> CaseFact:
    """Allow owner to edit, re-classify, or confirm an extracted case fact."""
    get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    fact = db.execute(
        select(CaseFact).where(
            CaseFact.id == fact_id,
            CaseFact.case_id == case_id,
            CaseFact.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if fact is None:
        raise AppError(code="case_fact_not_found", message="Case fact not found.", status_code=404)

    if fact_category is not None:
        fact.fact_category = fact_category.value
    if fact_text is not None and fact_text.strip():
        fact.fact_text = fact_text.strip()
    if verified_by_user is not None:
        fact.verified_by_user = verified_by_user
    if user_note is not None:
        fact.user_note = user_note.strip() or None

    db.commit()
    db.expire_all()
    db.refresh(fact)
    return fact


def update_owned_event(
    db: Session,
    *,
    case_id: uuid.UUID,
    event_id: uuid.UUID,
    owner_id: uuid.UUID,
    verification_status: TimelineVerificationStatus | None = None,
    event_date: date | None = None,
    title: str | None = None,
) -> CaseEvent:
    """Allow owner to verify or correct a chronological date entry."""
    get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    ev = db.execute(
        select(CaseEvent).where(
            CaseEvent.id == event_id,
            CaseEvent.case_id == case_id,
            CaseEvent.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if ev is None:
        raise AppError(
            code="case_event_not_found",
            message="Case event not found.",
            status_code=404,
        )

    if verification_status is not None:
        ev.verification_status = verification_status.value
    if event_date is not None:
        ev.event_date = event_date
        ev.date_label = event_date.isoformat()
    if title is not None and title.strip():
        ev.title = title.strip()

    db.commit()
    db.expire_all()
    db.refresh(ev)
    return ev


def update_owned_evidence(
    db: Session,
    *,
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    owner_id: uuid.UUID,
    evidence_status: EvidenceStatus | None = None,
    notes: str | None = None,
) -> CaseEvidence:
    """Allow owner to update evidence verification status or notes."""
    get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=False)
    item = db.execute(
        select(CaseEvidence).where(
            CaseEvidence.id == evidence_id,
            CaseEvidence.case_id == case_id,
            CaseEvidence.owner_id == owner_id,
        )
    ).scalar_one_or_none()
    if item is None:
        raise AppError(
            code="case_evidence_not_found",
            message="Case evidence item not found.",
            status_code=404,
        )
    if evidence_status is not None:
        item.evidence_status = evidence_status.value
    if notes is not None:
        item.notes = notes.strip() or None
    db.commit()
    db.expire_all()
    db.refresh(item)
    return item


def delete_owned_case(
    db: Session,
    *,
    case_id: uuid.UUID,
    owner_id: uuid.UUID,
    storage: ObjectStorage,
    request_id: str = "unknown",
) -> None:
    """Permanently delete user's private case workspace and stored files."""
    case = get_owned_case(db, case_id=case_id, owner_id=owner_id, load_children=True)
    keys = [d.file_key for d in case.documents]
    db.delete(case)
    record_audit_log(
        db,
        actor_id=owner_id,
        action="case.deleted",
        entity="case",
        entity_id=str(case_id),
        after={"files_removed": len(keys)},
        request_id=request_id,
    )
    db.commit()
    for key in keys:
        storage.delete_object(key)
