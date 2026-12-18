"""Pydantic v2 schemas for legal sources, document ingestion, jobs, and review workflow."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from app.ingestion.models import (
    AuthorityLevel,
    DocumentStatus,
    DocumentType,
    JobStatus,
    ReviewDecision,
    SourceKind,
)


class SourceCreateRequest(BaseModel):
    """Register a legal corpus origin with licensing and terms metadata."""

    name: str = Field(min_length=2, max_length=200)
    source_kind: SourceKind
    base_url: HttpUrl
    licence: str = Field(min_length=2, max_length=200)
    terms_note: str | None = Field(default=None, max_length=2000)
    requires_permission_record: bool = False


class SourceResponse(BaseModel):
    """Registered legal source metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    source_kind: SourceKind
    base_url: str
    licence: str
    terms_note: str | None
    requires_permission_record: bool
    last_checked: datetime | None
    is_active: bool
    created_at: datetime


class PaginatedSourcesResponse(BaseModel):
    """Paginated legal source registry list."""

    items: list[SourceResponse]
    total: int
    page: int
    page_size: int


class IngestionJobResponse(BaseModel):
    """Ingestion pipeline execution status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    stage: str
    status: JobStatus
    error: str | None
    attempts: int
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime


class IngestionJobWithDocumentResponse(IngestionJobResponse):
    """Ingestion job enriched with parent document summary for admin monitoring."""

    document_title: str
    document_type: DocumentType
    document_status: DocumentStatus
    ocr_used: bool
    ocr_confidence: float | None


class PaginatedJobsResponse(BaseModel):
    """Paginated ingestion jobs response."""

    items: list[IngestionJobWithDocumentResponse]
    total: int
    page: int
    page_size: int


class ReviewRecordResponse(BaseModel):
    """Review decision record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    reviewer_id: uuid.UUID | None
    decision: ReviewDecision
    notes: str | None
    reviewed_metadata: dict[str, Any] | None
    created_at: datetime


class DocumentSummaryResponse(BaseModel):
    """Concise legal document record for queues and corpus listings."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    doc_type: DocumentType
    authority_level: AuthorityLevel
    title: str
    language: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    sha256: str
    source_url: str | None
    retrieved_at: datetime
    status: DocumentStatus
    version: int
    supersedes_document_id: uuid.UUID | None
    page_count: int | None
    ocr_used: bool
    ocr_confidence: float | None
    extraction_warnings: list[str] | None
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentSummaryResponse):
    """Full administrative review record including extracted text, jobs, and review history."""

    extracted_text: str | None
    metadata_json: dict[str, Any] | None
    jobs: list[IngestionJobResponse]
    reviews: list[ReviewRecordResponse]


class PaginatedDocumentsResponse(BaseModel):
    """Paginated document list."""

    items: list[DocumentSummaryResponse]
    total: int
    page: int
    page_size: int


class DocumentUploadResponse(BaseModel):
    """Result returned immediately after upload and extraction/OCR stage."""

    document: DocumentSummaryResponse
    job: IngestionJobResponse


class ReviewApproveRequest(BaseModel):
    """Approval payload allowing side-by-side metadata and text correction."""

    publish_immediately: bool = True
    title: str | None = Field(default=None, min_length=2, max_length=500)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    extracted_text: str | None = None
    metadata_updates: dict[str, Any] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class ReviewRejectRequest(BaseModel):
    """Terminal rejection payload."""

    notes: str = Field(min_length=3, max_length=2000)


class DocumentWithdrawRequest(BaseModel):
    """Withdrawal payload removing a published record from active search."""

    notes: str = Field(min_length=3, max_length=2000)
