"""Pydantic v2 schemas for courts, judgments, citations, treatments, and batch imports."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.judgments.models import CourtLevel, JudgmentRecordType, TreatmentRelation


class CourtCreateRequest(BaseModel):
    """Create a court or tribunal entry."""

    name: str = Field(min_length=2, max_length=200)
    short_code: str = Field(min_length=2, max_length=32)
    level: CourtLevel
    state: str | None = Field(default=None, max_length=100)
    official_url: str | None = Field(default=None, max_length=500)
    binding_scope: str = Field(min_length=3, max_length=255)


class CourtResponse(BaseModel):
    """Court metadata response."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    short_code: str
    level: CourtLevel
    state: str | None
    official_url: str | None
    binding_scope: str


class JudgmentParagraphResponse(BaseModel):
    """Numbered paragraph inside a judgment."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    para_number: int
    page_number: int | None
    text: str


class CitationResponse(BaseModel):
    """Extracted or linked legal citation."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    from_document_id: uuid.UUID
    to_document_id: uuid.UUID | None
    to_provision_id: uuid.UUID | None
    cited_label: str
    para_number: int | None


class TreatmentResponse(BaseModel):
    """Verified subsequent precedent treatment relationship."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    judgment_id: uuid.UUID
    earlier_judgment_id: uuid.UUID
    relation: TreatmentRelation
    evidence_para: int
    evidence_quote: str | None
    verified_by_id: uuid.UUID | None
    verified_at: datetime | None
    related_case_title: str | None = None
    related_citation: str | None = None


class JudgmentSummaryResponse(BaseModel):
    """Concise judgment metadata returned in search results."""

    id: uuid.UUID
    document_id: uuid.UUID
    court: CourtResponse
    record_type: JudgmentRecordType
    case_title: str
    case_number: str
    neutral_citation: str | None
    reported_citation: str | None
    bench: str | None
    judges: list[str]
    decision_date: date | None
    disposal: str | None
    acts_referenced: list[str]
    sections_referenced: list[str]
    articles_referenced: list[str]
    attribution: str | None
    verification_status: str
    snippet: str = ""
    matching_para: int | None = None


class JudgmentDetailResponse(JudgmentSummaryResponse):
    """Complete judgment viewer payload with paragraphs, citations, and verified treatments."""

    source_url: str | None
    sha256: str
    pdf_url: str
    ai_summary: str | None
    paragraphs: list[JudgmentParagraphResponse]
    citations: list[CitationResponse]
    treatments_given: list[TreatmentResponse]
    treatments_received: list[TreatmentResponse]


class JudgmentSearchRequest(BaseModel):
    """Multi-filter search query across published judgments."""

    q: str | None = None
    court_id: uuid.UUID | None = None
    court_level: CourtLevel | None = None
    state: str | None = None
    date_from: date | None = None
    date_to: date | None = None
    judge: str | None = None
    case_number: str | None = None
    citation: str | None = None
    act: str | None = None
    section: str | None = None
    article: str | None = None
    disposal: str | None = None
    record_type: JudgmentRecordType | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class PaginatedJudgmentsResponse(BaseModel):
    """Paginated judgment search response."""

    items: list[JudgmentSummaryResponse]
    total: int
    page: int
    page_size: int


class SimilarJudgmentsRequest(BaseModel):
    """Find comparable judgments by anchor judgment_id or text."""

    judgment_id: uuid.UUID | None = None
    query_text: str | None = None
    limit: int = Field(default=10, ge=1, le=25)


class SimilarJudgmentItem(BaseModel):
    """Comparable judgment with explicit matching factors (no win percentage)."""

    judgment: JudgmentSummaryResponse
    comparison_factors: list[str]


class SimilarJudgmentsResponse(BaseModel):
    """List of comparable judgments."""

    items: list[SimilarJudgmentItem]


class JudgmentCitationsResponse(BaseModel):
    """Citations and verified precedent treatment summary for a judgment."""

    judgment_id: uuid.UUID
    citations: list[CitationResponse]
    treatments_given: list[TreatmentResponse]
    treatments_received: list[TreatmentResponse]


class JudgmentCreateRequest(BaseModel):
    """Register judgment metadata for an ingested Document."""

    document_id: uuid.UUID
    court_id: uuid.UUID
    record_type: JudgmentRecordType = JudgmentRecordType.FINAL_JUDGMENT
    case_title: str = Field(min_length=2, max_length=500)
    case_number: str = Field(min_length=1, max_length=200)
    neutral_citation: str | None = Field(default=None, max_length=128)
    reported_citation: str | None = Field(default=None, max_length=255)
    bench: str | None = Field(default=None, max_length=255)
    judges: list[str] | None = None
    decision_date: date | None = None
    disposal: str | None = Field(default=None, max_length=128)
    attribution: str | None = Field(default=None, max_length=500)


class TreatmentCreateRequest(BaseModel):
    """Record a human-verified precedent treatment relationship."""

    earlier_judgment_id: uuid.UUID
    relation: TreatmentRelation
    evidence_para: int = Field(ge=1)
    evidence_quote: str | None = Field(default=None, max_length=2000)


class BatchImportRequest(BaseModel):
    """Trigger resumable, idempotent SC archive import."""

    feed_type: Literal["aws_sc", "local_dir"] = "local_dir"
    local_directory: str | None = None
    year_filter: int | None = Field(default=None, ge=1950, le=2100)
    limit: int = Field(default=50, ge=1, le=500)
    resume: bool = True
    publish_verified: bool = True


class BatchImportResponse(BaseModel):
    """Summary returned after a judgment batch import run."""

    source_name: str
    year_filter: int | None
    processed_count: int
    skipped_count: int
    failed_count: int
    last_cursor: str | None
    checkpoint_id: uuid.UUID
    errors: list[str]
