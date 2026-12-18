"""Document ingestion, deduplication, review workflow, and corpus visibility rules."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import LocalFilesystemObjectStorage, ObjectStorage, S3ObjectStorage
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.ingestion.extract import extract_document_content
from app.ingestion.models import (
    SEARCHABLE_DOCUMENT_STATUSES,
    Document,
    DocumentReview,
    DocumentStatus,
    DocumentType,
    IngestionJob,
    JobStatus,
    ReviewDecision,
    Source,
    compute_authority_level,
)
from app.ingestion.ocr import OCREngine, TesseractOCREngine
from app.ingestion.validation import validate_upload_bytes
from app.rag.models import Chunk, IndexStatus


def get_object_storage() -> ObjectStorage:
    """Resolve configured ObjectStorage adapter (S3/MinIO or local filesystem)."""
    settings = get_settings()
    if settings.OBJECT_STORAGE_BACKEND == "local":
        return LocalFilesystemObjectStorage(settings.LOCAL_STORAGE_PATH)
    return S3ObjectStorage(
        endpoint_url=settings.S3_ENDPOINT,
        access_key=settings.S3_ACCESS_KEY,
        secret_key=settings.S3_SECRET_KEY,
        bucket=settings.S3_BUCKET,
        region=settings.S3_REGION,
    )


def get_ocr_engine() -> OCREngine:
    """Resolve OCR engine dependency."""
    return TesseractOCREngine()


def ingest_uploaded_document(
    db: Session,
    *,
    storage: ObjectStorage,
    ocr_engine: OCREngine,
    settings: Settings,
    actor_id: uuid.UUID,
    source_id: uuid.UUID,
    doc_type: DocumentType,
    title: str,
    language: str,
    filename: str,
    file_bytes: bytes,
    source_url: str | None = None,
    supersedes_document_id: uuid.UUID | None = None,
    request_id: str = "unknown",
) -> tuple[Document, IngestionJob]:
    """Validate, deduplicate, store original, extract/OCR, and queue for admin review."""
    source = db.execute(select(Source).where(Source.id == source_id)).scalar_one_or_none()
    if source is None or not source.is_active:
        raise AppError(
            code="source_not_found",
            message="Active legal source not found.",
            status_code=404,
        )

    validated = validate_upload_bytes(
        filename=filename,
        data=file_bytes,
        max_bytes=settings.MAX_INGESTION_FILE_BYTES,
    )

    existing_dup = db.execute(
        select(Document).where(Document.sha256 == validated.sha256)
    ).scalar_one_or_none()
    if existing_dup is not None:
        raise AppError(
            code="duplicate_document",
            message=(
                f"Duplicate document rejected: identical SHA-256 already exists "
                f"(document_id={existing_dup.id})."
            ),
            status_code=409,
        )

    next_version = 1
    if supersedes_document_id is not None:
        prior = db.execute(
            select(Document).where(Document.id == supersedes_document_id)
        ).scalar_one_or_none()
        if prior is None:
            raise AppError(
                code="superseded_target_not_found",
                message="Document to supersede was not found.",
                status_code=404,
            )
        next_version = prior.version + 1

    doc_id = uuid.uuid4()
    file_key = f"corpus/{doc_id}/{validated.safe_filename}"
    storage.put_bytes(file_key, file_bytes, validated.mime_type)

    now = datetime.now(UTC)
    authority_level = compute_authority_level(doc_type).value

    document = Document(
        id=doc_id,
        source_id=source.id,
        uploaded_by_id=actor_id,
        doc_type=doc_type.value,
        authority_level=authority_level,
        title=title.strip(),
        language=language.strip().lower() or "en",
        original_filename=validated.safe_filename,
        mime_type=validated.mime_type,
        file_size_bytes=validated.size_bytes,
        file_key=file_key,
        sha256=validated.sha256,
        source_url=source_url.strip() if source_url else None,
        retrieved_at=now,
        status=DocumentStatus.UPLOADED.value,
        version=next_version,
        supersedes_document_id=supersedes_document_id,
    )
    db.add(document)
    db.flush()

    job = IngestionJob(
        document_id=document.id,
        stage="extraction",
        status=JobStatus.RUNNING.value,
        started_at=now,
    )
    db.add(job)
    db.flush()

    try:
        extraction = extract_document_content(
            data=file_bytes,
            mime_type=validated.mime_type,
            language=document.language,
            ocr_confidence_threshold=settings.OCR_CONFIDENCE_THRESHOLD,
            ocr_engine=ocr_engine,
        )
        document.extracted_text = extraction.text
        document.page_count = extraction.page_count
        document.ocr_used = extraction.ocr_used
        document.ocr_confidence = extraction.ocr_confidence
        document.extraction_warnings = extraction.warnings
        document.status = (
            DocumentStatus.OCR_REQUIRED.value
            if extraction.needs_ocr_review
            else DocumentStatus.IN_REVIEW.value
        )

        job.stage = "review"
        job.status = (
            JobStatus.NEEDS_OCR.value if extraction.needs_ocr_review else JobStatus.COMPLETED.value
        )
        job.finished_at = datetime.now(UTC)
    except Exception as exc:
        job.status = JobStatus.FAILED.value
        job.error = type(exc).__name__
        job.finished_at = datetime.now(UTC)
        document.extraction_warnings = [f"extraction_failed:{type(exc).__name__}"]

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.ingestion_uploaded",
        entity="document",
        entity_id=str(document.id),
        after={
            "doc_type": document.doc_type,
            "authority_level": document.authority_level,
            "status": document.status,
            "sha256": document.sha256,
            "ocr_used": document.ocr_used,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(document)
    db.refresh(job)
    return document, job


def approve_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    publish_immediately: bool = True,
    title: str | None = None,
    language: str | None = None,
    extracted_text: str | None = None,
    metadata_updates: dict[str, Any] | None = None,
    notes: str | None = None,
    request_id: str = "unknown",
) -> Document:
    """Approve (and optionally publish) a reviewed legal document."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    if doc.status == DocumentStatus.REJECTED.value:
        raise AppError(
            code="invalid_status_transition",
            message="Rejected documents are terminal and cannot be approved.",
            status_code=409,
        )

    before_status = doc.status
    if title is not None and title.strip():
        doc.title = title.strip()
    if language is not None and language.strip():
        doc.language = language.strip().lower()
    if extracted_text is not None:
        doc.extracted_text = extracted_text
    if metadata_updates is not None:
        merged = dict(doc.metadata_json or {})
        merged.update(metadata_updates)
        doc.metadata_json = merged

    if not (doc.extracted_text and doc.extracted_text.strip()):
        raise AppError(
            code="missing_extracted_text",
            message="Document cannot be approved without verified extracted text.",
            status_code=400,
        )

    now = datetime.now(UTC)
    target_status = (
        DocumentStatus.PUBLISHED.value if publish_immediately else DocumentStatus.APPROVED.value
    )
    doc.status = target_status
    if publish_immediately:
        doc.published_at = now

    if doc.supersedes_document_id is not None:
        prior = db.execute(
            select(Document).where(Document.id == doc.supersedes_document_id)
        ).scalar_one_or_none()
        if prior is not None and prior.status in SEARCHABLE_DOCUMENT_STATUSES:
            prior.status = DocumentStatus.SUPERSEDED.value
            db.execute(
                update(Chunk)
                .where(Chunk.document_id == prior.id)
                .values(index_status=IndexStatus.REMOVED.value)
            )
            db.add(
                DocumentReview(
                    document_id=prior.id,
                    reviewer_id=reviewer_id,
                    decision=ReviewDecision.SUPERSEDED.value,
                    notes=f"Superseded by document {doc.id} (v{doc.version})",
                )
            )

    db.add(
        DocumentReview(
            document_id=doc.id,
            reviewer_id=reviewer_id,
            decision=(
                ReviewDecision.PUBLISHED.value
                if publish_immediately
                else ReviewDecision.APPROVED.value
            ),
            notes=notes,
            reviewed_metadata=doc.metadata_json,
        )
    )
    record_audit_log(
        db,
        actor_id=reviewer_id,
        action="admin.document_approved",
        entity="document",
        entity_id=str(doc.id),
        before={"status": before_status},
        after={"status": doc.status, "version": doc.version},
        request_id=request_id,
    )
    db.commit()
    db.refresh(doc)
    return doc


def reject_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    notes: str,
    request_id: str = "unknown",
) -> Document:
    """Reject a document permanently so it can never enter the searchable corpus."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    if doc.status in (DocumentStatus.PUBLISHED.value, DocumentStatus.APPROVED.value):
        raise AppError(
            code="use_withdraw_for_approved",
            message="Approved or published documents must be withdrawn rather than rejected.",
            status_code=409,
        )

    before_status = doc.status
    doc.status = DocumentStatus.REJECTED.value
    db.add(
        DocumentReview(
            document_id=doc.id,
            reviewer_id=reviewer_id,
            decision=ReviewDecision.REJECTED.value,
            notes=notes.strip(),
        )
    )
    record_audit_log(
        db,
        actor_id=reviewer_id,
        action="admin.document_rejected",
        entity="document",
        entity_id=str(doc.id),
        before={"status": before_status},
        after={"status": doc.status, "notes": notes.strip()},
        request_id=request_id,
    )
    db.commit()
    db.refresh(doc)
    return doc


def withdraw_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    reviewer_id: uuid.UUID,
    notes: str,
    request_id: str = "unknown",
) -> Document:
    """Withdraw an approved/published document from active search while keeping history."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    before_status = doc.status
    doc.status = DocumentStatus.WITHDRAWN.value
    db.execute(
        update(Chunk)
        .where(Chunk.document_id == doc.id)
        .values(index_status=IndexStatus.REMOVED.value)
    )
    db.add(
        DocumentReview(
            document_id=doc.id,
            reviewer_id=reviewer_id,
            decision=ReviewDecision.WITHDRAWN.value,
            notes=notes.strip(),
        )
    )
    record_audit_log(
        db,
        actor_id=reviewer_id,
        action="admin.document_withdrawn",
        entity="document",
        entity_id=str(doc.id),
        before={"status": before_status},
        after={"status": doc.status, "notes": notes.strip()},
        request_id=request_id,
    )
    db.commit()
    db.refresh(doc)
    return doc


def list_searchable_documents(
    db: Session,
    *,
    query: str | None = None,
    doc_type: DocumentType | None = None,
    authority_level: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Document], int]:
    """Return ONLY approved or published documents; unapproved text is never searchable."""
    stmt = select(Document).where(Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES))
    if doc_type is not None:
        stmt = stmt.where(Document.doc_type == doc_type.value)
    if authority_level is not None:
        stmt = stmt.where(Document.authority_level == authority_level)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(Document.title.ilike(pattern) | Document.extracted_text.ilike(pattern))

    all_matching = db.execute(stmt.order_by(Document.updated_at.desc())).scalars().all()
    total = len(all_matching)
    start = (page - 1) * page_size
    return list(all_matching[start : start + page_size]), total
