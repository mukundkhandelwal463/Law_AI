"""Admin ingestion, review queue, and published-only corpus query endpoints."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.auth.dependencies import require_roles
from app.auth.models import User, UserRole
from app.core.adapters import ObjectStorage
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.ingestion.models import (
    Document,
    DocumentStatus,
    DocumentType,
    IngestionJob,
    Source,
)
from app.ingestion.ocr import OCREngine
from app.ingestion.service import (
    approve_document,
    get_object_storage,
    get_ocr_engine,
    ingest_uploaded_document,
    list_searchable_documents,
    reject_document,
    withdraw_document,
)
from app.schemas.ingestion import (
    DocumentDetailResponse,
    DocumentSummaryResponse,
    DocumentUploadResponse,
    DocumentWithdrawRequest,
    IngestionJobResponse,
    IngestionJobWithDocumentResponse,
    PaginatedDocumentsResponse,
    PaginatedJobsResponse,
    PaginatedSourcesResponse,
    ReviewApproveRequest,
    ReviewRecordResponse,
    ReviewRejectRequest,
    SourceCreateRequest,
    SourceResponse,
)

admin_ingestion_router = APIRouter(prefix="/admin", tags=["admin-ingestion"])
legal_corpus_router = APIRouter(prefix="/legal", tags=["legal-corpus"])

REVIEWER_ROLES = (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


@admin_ingestion_router.get(
    "/sources",
    response_model=PaginatedSourcesResponse,
    summary="List registered legal sources",
)
def list_sources(
    _actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PaginatedSourcesResponse:
    """Return registered legal data sources."""
    total = int(db.execute(select(func.count()).select_from(Source)).scalar_one())
    rows = (
        db.execute(
            select(Source)
            .order_by(Source.name.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return PaginatedSourcesResponse(
        items=[SourceResponse.model_validate(s) for s in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@admin_ingestion_router.post(
    "/sources",
    response_model=SourceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new legal source",
)
def create_source(
    payload: SourceCreateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> SourceResponse:
    """Register an official, open-archive, third-party, or licensed book source."""
    name_clean = payload.name.strip()
    existing = db.execute(select(Source).where(Source.name == name_clean)).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="source_exists",
            message="A legal source with this name already exists.",
            status_code=409,
        )

    source = Source(
        name=name_clean,
        source_kind=payload.source_kind.value,
        base_url=str(payload.base_url),
        licence=payload.licence.strip(),
        terms_note=payload.terms_note.strip() if payload.terms_note else None,
        requires_permission_record=payload.requires_permission_record,
    )
    db.add(source)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor.id,
        action="admin.source_created",
        entity="source",
        entity_id=str(source.id),
        after={"name": source.name, "source_kind": source.source_kind, "licence": source.licence},
        request_id=_request_id(request),
    )
    db.commit()
    db.refresh(source)
    return SourceResponse.model_validate(source)


@admin_ingestion_router.post(
    "/ingestion/upload",
    response_model=DocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and extract a legal document into the review queue",
)
async def upload_document(
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    ocr_engine: Annotated[OCREngine, Depends(get_ocr_engine)],
    file: UploadFile = File(...),
    source_id: uuid.UUID = Form(...),
    doc_type: DocumentType = Form(...),
    title: str = Form(..., min_length=2, max_length=500),
    language: str = Form("en", min_length=2, max_length=16),
    source_url: str | None = Form(None),
    supersedes_document_id: uuid.UUID | None = Form(None),
) -> DocumentUploadResponse:
    """Validate, deduplicate by SHA-256, store original, extract/OCR, and queue for review."""
    raw_bytes = await file.read()
    document, job = ingest_uploaded_document(
        db,
        storage=storage,
        ocr_engine=ocr_engine,
        settings=settings,
        actor_id=actor.id,
        source_id=source_id,
        doc_type=doc_type,
        title=title,
        language=language,
        filename=file.filename or "upload.pdf",
        file_bytes=raw_bytes,
        source_url=source_url,
        supersedes_document_id=supersedes_document_id,
        request_id=_request_id(request),
    )
    return DocumentUploadResponse(
        document=DocumentSummaryResponse.model_validate(document),
        job=IngestionJobResponse.model_validate(job),
    )


@admin_ingestion_router.get(
    "/ingestion/jobs",
    response_model=PaginatedJobsResponse,
    summary="List ingestion pipeline jobs",
)
def list_ingestion_jobs(
    _actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PaginatedJobsResponse:
    """List ingestion jobs ordered newest first."""
    total = int(db.execute(select(func.count()).select_from(IngestionJob)).scalar_one())
    jobs = (
        db.execute(
            select(IngestionJob)
            .options(joinedload(IngestionJob.document))
            .order_by(IngestionJob.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    items = [
        IngestionJobWithDocumentResponse(
            id=job.id,
            document_id=job.document_id,
            stage=job.stage,
            status=job.status,
            error=job.error,
            attempts=job.attempts,
            started_at=job.started_at,
            finished_at=job.finished_at,
            created_at=job.created_at,
            document_title=job.document.title,
            document_type=DocumentType(job.document.doc_type),
            document_status=DocumentStatus(job.document.status),
            ocr_used=job.document.ocr_used,
            ocr_confidence=job.document.ocr_confidence,
        )
        for job in jobs
    ]
    return PaginatedJobsResponse(items=items, total=total, page=page, page_size=page_size)


@admin_ingestion_router.get(
    "/review-queue",
    response_model=PaginatedDocumentsResponse,
    summary="List documents awaiting or completed review",
)
def list_review_queue(
    _actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    status_filter: str = Query(default="pending", alias="status"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PaginatedDocumentsResponse:
    """List documents for administrative review."""
    stmt = select(Document)
    if status_filter == "pending":
        stmt = stmt.where(
            Document.status.in_(
                [
                    DocumentStatus.UPLOADED.value,
                    DocumentStatus.EXTRACTED.value,
                    DocumentStatus.OCR_REQUIRED.value,
                    DocumentStatus.IN_REVIEW.value,
                ]
            )
        )
    elif status_filter != "all":
        stmt = stmt.where(Document.status == status_filter)

    matching = db.execute(stmt.order_by(Document.created_at.desc())).scalars().all()
    total = len(matching)
    start = (page - 1) * page_size
    page_rows = matching[start : start + page_size]
    return PaginatedDocumentsResponse(
        items=[DocumentSummaryResponse.model_validate(doc) for doc in page_rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@admin_ingestion_router.get(
    "/documents/{document_id}",
    response_model=DocumentDetailResponse,
    summary="Get full document detail for side-by-side review",
)
def get_document_detail(
    document_id: uuid.UUID,
    _actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentDetailResponse:
    """Return extracted text, warnings, jobs, and review history."""
    doc = (
        db.execute(
            select(Document)
            .options(joinedload(Document.jobs), joinedload(Document.reviews))
            .where(Document.id == document_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    return DocumentDetailResponse(
        **DocumentSummaryResponse.model_validate(doc).model_dump(),
        extracted_text=doc.extracted_text,
        metadata_json=doc.metadata_json,
        jobs=[IngestionJobResponse.model_validate(j) for j in doc.jobs],
        reviews=[ReviewRecordResponse.model_validate(r) for r in doc.reviews],
    )


@admin_ingestion_router.get(
    "/documents/{document_id}/original",
    summary="Stream untouched original document bytes for side-by-side verification",
)
def get_document_original(
    document_id: uuid.UUID,
    _actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> Response:
    """Serve stored original document file safely for admin verification."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    raw_bytes = storage.get_bytes(doc.file_key)
    disposition = "inline" if doc.mime_type in ("application/pdf", "text/plain") else "attachment"
    return Response(
        content=raw_bytes,
        media_type=doc.mime_type,
        headers={
            "Content-Disposition": f'{disposition}; filename="{doc.original_filename}"',
            "X-Content-Type-Options": "nosniff",
        },
    )


@admin_ingestion_router.post(
    "/review/{document_id}/approve",
    response_model=DocumentSummaryResponse,
    summary="Approve and optionally publish a reviewed document",
)
def approve_review_document(
    document_id: uuid.UUID,
    payload: ReviewApproveRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentSummaryResponse:
    """Approve extracted content and publish into searchable corpus."""
    doc = approve_document(
        db,
        document_id=document_id,
        reviewer_id=actor.id,
        publish_immediately=payload.publish_immediately,
        title=payload.title,
        language=payload.language,
        extracted_text=payload.extracted_text,
        metadata_updates=payload.metadata_updates,
        notes=payload.notes,
        request_id=_request_id(request),
    )
    return DocumentSummaryResponse.model_validate(doc)


@admin_ingestion_router.post(
    "/review/{document_id}/reject",
    response_model=DocumentSummaryResponse,
    summary="Terminally reject an ingested document",
)
def reject_review_document(
    document_id: uuid.UUID,
    payload: ReviewRejectRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentSummaryResponse:
    """Mark document as rejected (terminal)."""
    doc = reject_document(
        db,
        document_id=document_id,
        reviewer_id=actor.id,
        notes=payload.notes,
        request_id=_request_id(request),
    )
    return DocumentSummaryResponse.model_validate(doc)


@admin_ingestion_router.post(
    "/documents/{document_id}/withdraw",
    response_model=DocumentSummaryResponse,
    summary="Withdraw an approved or published document from search",
)
def withdraw_published_document(
    document_id: uuid.UUID,
    payload: DocumentWithdrawRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> DocumentSummaryResponse:
    """Withdraw a document while retaining version and audit history."""
    doc = withdraw_document(
        db,
        document_id=document_id,
        reviewer_id=actor.id,
        notes=payload.notes,
        request_id=_request_id(request),
    )
    return DocumentSummaryResponse.model_validate(doc)


@legal_corpus_router.get(
    "/documents",
    response_model=PaginatedDocumentsResponse,
    summary="List approved and published legal corpus documents",
)
def search_approved_documents(
    db: Annotated[Session, Depends(get_db)],
    q: str | None = Query(default=None),
    doc_type: DocumentType | None = Query(default=None),
    authority_level: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedDocumentsResponse:
    """Return ONLY approved/published records; unapproved text never appears."""
    rows, total = list_searchable_documents(
        db,
        query=q,
        doc_type=doc_type,
        authority_level=authority_level,
        page=page,
        page_size=page_size,
    )
    return PaginatedDocumentsResponse(
        items=[DocumentSummaryResponse.model_validate(d) for d in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
