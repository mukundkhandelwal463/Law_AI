"""SQLAlchemy models for legal sources, documents, ingestion jobs, and admin reviews."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class SourceKind(StrEnum):
    """Legal source category tracking official vs third-party/licensed provenance."""

    OFFICIAL = "official"
    OPEN_ARCHIVE = "open_archive"
    THIRD_PARTY = "third_party"
    LICENSED_BOOK = "licensed_book"


class DocumentType(StrEnum):
    """Supported legal document categories."""

    CONSTITUTION = "constitution"
    LEGISLATION = "legislation"
    JUDGMENT = "judgment"
    COURT_ORDER = "court_order"
    NOTIFICATION = "notification"
    BOOK = "book"
    COMMENTARY = "commentary"
    ACADEMIC_PAPER = "academic_paper"


class AuthorityLevel(StrEnum):
    """Primary official law vs secondary commentary separation."""

    PRIMARY = "primary"
    SECONDARY = "secondary"


SECONDARY_DOC_TYPES: frozenset[DocumentType] = frozenset(
    {
        DocumentType.BOOK,
        DocumentType.COMMENTARY,
        DocumentType.ACADEMIC_PAPER,
    }
)


def compute_authority_level(doc_type: DocumentType) -> AuthorityLevel:
    """Enforce primary vs secondary classification deterministically from document type."""
    if doc_type in SECONDARY_DOC_TYPES:
        return AuthorityLevel.SECONDARY
    return AuthorityLevel.PRIMARY


class DocumentStatus(StrEnum):
    """Lifecycle states for ingested legal documents."""

    UPLOADED = "uploaded"
    EXTRACTED = "extracted"
    OCR_REQUIRED = "ocr_required"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"
    REJECTED = "rejected"


SEARCHABLE_DOCUMENT_STATUSES: tuple[str, str] = (
    DocumentStatus.APPROVED.value,
    DocumentStatus.PUBLISHED.value,
)


class JobStatus(StrEnum):
    """Ingestion pipeline job states."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    NEEDS_OCR = "needs_ocr"
    FAILED = "failed"


class ReviewDecision(StrEnum):
    """Administrative review outcomes."""

    APPROVED = "approved"
    PUBLISHED = "published"
    REJECTED = "rejected"
    NEEDS_CORRECTION = "needs_correction"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


class Source(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Registered legal corpus origin with explicit licence and terms metadata."""

    __tablename__ = "sources"

    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    base_url: Mapped[str] = mapped_column(String(500), nullable=False)
    licence: Mapped[str] = mapped_column(String(200), nullable=False)
    terms_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    requires_permission_record: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_checked: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    documents: Mapped[list["Document"]] = relationship(back_populates="source")


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Official legal document or secondary book/paper record with provenance and versioning."""

    __tablename__ = "documents"

    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    uploaded_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    authority_level: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    supersedes_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocr_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    extraction_warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    source: Mapped[Source] = relationship(back_populates="documents")
    jobs: Mapped[list["IngestionJob"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    reviews: Mapped[list["DocumentReview"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class IngestionJob(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Execution status for document validation, extraction, and OCR jobs."""

    __tablename__ = "ingestion_jobs"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    document: Mapped[Document] = relationship(back_populates="jobs")


class DocumentReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable administrative review decision record."""

    __tablename__ = "reviews"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reviewer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    decision: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    document: Mapped[Document] = relationship(back_populates="reviews")
