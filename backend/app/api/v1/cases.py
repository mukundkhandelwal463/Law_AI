"""Private Case Workspace endpoints strictly isolated per owner_id (+ PostgreSQL RLS)."""

import uuid
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.cases.models import CaseDocType, CaseWorkspace
from app.cases.service import (
    create_case_workspace,
    delete_owned_case,
    get_owned_case,
    get_owned_case_document_bytes,
    list_owned_cases,
    run_case_analysis,
    update_case_workspace,
    update_owned_event,
    update_owned_evidence,
    update_owned_fact,
    upload_case_document,
)
from app.core.adapters import ObjectStorage
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ingestion.ocr import OCREngine
from app.ingestion.service import get_object_storage, get_ocr_engine
from app.schemas.auth import MessageResponse
from app.schemas.cases import (
    CaseAnalysisResponse,
    CaseCreateRequest,
    CaseDetailResponse,
    CaseDocumentResponse,
    CaseEventResponse,
    CaseEventUpdateRequest,
    CaseEvidenceResponse,
    CaseEvidenceUpdateRequest,
    CaseFactResponse,
    CaseFactUpdateRequest,
    CaseIssueResponse,
    CasePartyResponse,
    CaseSummaryResponse,
    CaseUpdateRequest,
    PaginatedCasesResponse,
)

cases_router = APIRouter(prefix="/cases", tags=["private-cases"])


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _serialize_case_detail(case: CaseWorkspace) -> CaseDetailResponse:
    latest = case.analyses[0] if case.analyses else None
    return CaseDetailResponse(
        case=CaseSummaryResponse.model_validate(case),
        parties=[CasePartyResponse.model_validate(p) for p in case.parties],
        documents=[CaseDocumentResponse.model_validate(d) for d in case.documents],
        facts=[CaseFactResponse.model_validate(f) for f in case.facts],
        issues=[CaseIssueResponse.model_validate(i) for i in case.issues],
        events=[CaseEventResponse.model_validate(e) for e in case.events],
        evidence=[CaseEvidenceResponse.model_validate(ev) for ev in case.evidence_items],
        latest_analysis=CaseAnalysisResponse.model_validate(latest) if latest else None,
    )


@cases_router.post(
    "",
    status_code=201,
    response_model=CaseDetailResponse,
    summary="Create a new private case workspace",
)
def create_case(
    payload: CaseCreateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseDetailResponse:
    """Create a confidential case workspace owned strictly by the authenticated user."""
    case = create_case_workspace(
        db,
        owner_id=current_user.id,
        title=payload.title,
        category=payload.category,
        user_role=payload.user_role,
        court_name=payload.court_name,
        state=payload.state,
        case_number=payload.case_number,
        current_stage=payload.current_stage,
        incident_date=payload.incident_date,
        filing_date=payload.filing_date,
        summary=payload.summary,
        relief_sought=payload.relief_sought,
        opposing_party=payload.opposing_party,
        request_id=_request_id(request),
    )
    return _serialize_case_detail(case)


@cases_router.get(
    "",
    response_model=PaginatedCasesResponse,
    summary="List private case workspaces belonging to current user",
)
def list_cases(
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedCasesResponse:
    """Return owner-isolated list of private case workspaces."""
    items, total = list_owned_cases(db, owner_id=current_user.id, page=page, page_size=page_size)
    return PaginatedCasesResponse(
        items=[CaseSummaryResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@cases_router.get(
    "/{case_id}",
    response_model=CaseDetailResponse,
    summary="Inspect an owned private case workspace",
)
def get_case(
    case_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseDetailResponse:
    """Return full case intelligence details; rejects cross-user requests with 403."""
    case = get_owned_case(db, case_id=case_id, owner_id=current_user.id, load_children=True)
    return _serialize_case_detail(case)


@cases_router.patch(
    "/{case_id}",
    response_model=CaseDetailResponse,
    summary="Update owned case metadata, incident date, or summary",
)
def patch_case(
    case_id: uuid.UUID,
    payload: CaseUpdateRequest,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseDetailResponse:
    """Edit private case metadata safely."""
    case = update_case_workspace(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        title=payload.title,
        court_name=payload.court_name,
        state=payload.state,
        case_number=payload.case_number,
        current_stage=payload.current_stage,
        incident_date=payload.incident_date,
        filing_date=payload.filing_date,
        summary=payload.summary,
        relief_sought=payload.relief_sought,
        request_id=_request_id(request),
    )
    return _serialize_case_detail(case)


@cases_router.post(
    "/{case_id}/documents",
    status_code=201,
    response_model=CaseDocumentResponse,
    summary="Upload confidential PDF, DOCX, TXT, PNG, or JPG evidence into private case",
)
async def upload_document_to_case(
    case_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    ocr_engine: Annotated[OCREngine, Depends(get_ocr_engine)],
    file: UploadFile = File(...),
    case_doc_type: CaseDocType = Form(CaseDocType.OTHER),
    title: str = Form(..., min_length=2, max_length=300),
    document_date: date | None = Form(None),
    source_label: str | None = Form(None),
) -> CaseDocumentResponse:
    """Store confidential case evidence strictly inside isolated private storage."""
    raw_bytes = await file.read()
    doc = upload_case_document(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        storage=storage,
        ocr_engine=ocr_engine,
        settings=settings,
        case_doc_type=case_doc_type,
        title=title,
        filename=file.filename or "case_document.pdf",
        file_bytes=raw_bytes,
        document_date=document_date,
        source_label=source_label,
        request_id=_request_id(request),
    )
    return CaseDocumentResponse.model_validate(doc)


@cases_router.get(
    "/{case_id}/documents/{document_id}/original",
    summary="Download untouched private case file (owner-only)",
)
def download_case_document_original(
    case_id: uuid.UUID,
    document_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> Response:
    """Stream private case attachment after server-side ownership verification."""
    doc, raw = get_owned_case_document_bytes(
        db,
        case_id=case_id,
        document_id=document_id,
        owner_id=current_user.id,
        storage=storage,
    )
    return Response(
        content=raw,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@cases_router.post(
    "/{case_id}/analyse",
    response_model=CaseDetailResponse,
    summary="Run case understanding to extract alleged vs established facts, issues & chronology",
)
def analyse_case(
    case_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseDetailResponse:
    """Extract facts, legal issues, chronology, and evidence gaps for owned case."""
    case = run_case_analysis(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        request_id=_request_id(request),
    )
    return _serialize_case_detail(case)


@cases_router.get(
    "/{case_id}/timeline",
    response_model=list[CaseEventResponse],
    summary="List chronological events and verification status for owned case",
)
def get_case_timeline(
    case_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[CaseEventResponse]:
    """Return chronological timeline strictly filtered by owner_id."""
    case = get_owned_case(db, case_id=case_id, owner_id=current_user.id, load_children=True)
    return [CaseEventResponse.model_validate(e) for e in case.events]


@cases_router.get(
    "/{case_id}/evidence",
    response_model=list[CaseEvidenceResponse],
    summary="List evidence inventory and missing-record warnings for owned case",
)
def get_case_evidence(
    case_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> list[CaseEvidenceResponse]:
    """Return private evidence inventory strictly filtered by owner_id."""
    case = get_owned_case(db, case_id=case_id, owner_id=current_user.id, load_children=True)
    return [CaseEvidenceResponse.model_validate(ev) for ev in case.evidence_items]


@cases_router.patch(
    "/{case_id}/facts/{fact_id}",
    response_model=CaseFactResponse,
    summary="Edit or confirm an extracted case fact",
)
def patch_case_fact(
    case_id: uuid.UUID,
    fact_id: uuid.UUID,
    payload: CaseFactUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseFactResponse:
    """Allow owner to verify or reclassify extracted facts."""
    fact = update_owned_fact(
        db,
        case_id=case_id,
        fact_id=fact_id,
        owner_id=current_user.id,
        fact_category=payload.fact_category,
        fact_text=payload.fact_text,
        verified_by_user=payload.verified_by_user,
        user_note=payload.user_note,
    )
    return CaseFactResponse.model_validate(fact)


@cases_router.patch(
    "/{case_id}/events/{event_id}",
    response_model=CaseEventResponse,
    summary="Verify or update a case timeline event",
)
def patch_case_event(
    case_id: uuid.UUID,
    event_id: uuid.UUID,
    payload: CaseEventUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseEventResponse:
    """Allow owner to confirm dates requiring advocate review."""
    ev = update_owned_event(
        db,
        case_id=case_id,
        event_id=event_id,
        owner_id=current_user.id,
        verification_status=payload.verification_status,
        event_date=payload.event_date,
        title=payload.title,
    )
    return CaseEventResponse.model_validate(ev)


@cases_router.patch(
    "/{case_id}/evidence/{evidence_id}",
    response_model=CaseEvidenceResponse,
    summary="Update verification status or notes on a private evidence entry",
)
def patch_case_evidence(
    case_id: uuid.UUID,
    evidence_id: uuid.UUID,
    payload: CaseEvidenceUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> CaseEvidenceResponse:
    """Allow owner to mark evidence verified or annotate gaps."""
    item = update_owned_evidence(
        db,
        case_id=case_id,
        evidence_id=evidence_id,
        owner_id=current_user.id,
        evidence_status=payload.evidence_status,
        notes=payload.notes,
    )
    return CaseEvidenceResponse.model_validate(item)


@cases_router.delete(
    "/{case_id}",
    response_model=MessageResponse,
    summary="Permanently delete owned private case workspace and attached files",
)
def delete_case(
    case_id: uuid.UUID,
    request: Request,
    current_user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> MessageResponse:
    """Delete private case records and object storage files safely."""
    delete_owned_case(
        db,
        case_id=case_id,
        owner_id=current_user.id,
        storage=storage,
        request_id=_request_id(request),
    )
    return MessageResponse(message="Private case workspace and attached files permanently deleted.")
