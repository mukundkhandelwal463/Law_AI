"""Pydantic v2 schemas for owner-isolated private case workspaces."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.cases.models import (
    CaseCategory,
    EvidenceStatus,
    FactCategory,
    TimelineVerificationStatus,
)


class CaseCreateRequest(BaseModel):
    """Create a private case workspace."""

    title: str = Field(min_length=2, max_length=300)
    category: CaseCategory = CaseCategory.CIVIL
    user_role: str = Field(default="petitioner", min_length=2, max_length=64)
    court_name: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    case_number: str | None = Field(default=None, max_length=200)
    current_stage: str | None = Field(default=None, max_length=128)
    incident_date: date | None = None
    filing_date: date | None = None
    summary: str | None = None
    relief_sought: str | None = None
    opposing_party: str | None = Field(default=None, max_length=255)


class CaseUpdateRequest(BaseModel):
    """Update owned case metadata or incident date."""

    title: str | None = Field(default=None, min_length=2, max_length=300)
    court_name: str | None = Field(default=None, max_length=255)
    state: str | None = Field(default=None, max_length=100)
    case_number: str | None = Field(default=None, max_length=200)
    current_stage: str | None = Field(default=None, max_length=128)
    incident_date: date | None = None
    filing_date: date | None = None
    summary: str | None = None
    relief_sought: str | None = None


class CasePartyResponse(BaseModel):
    """Party involved in a case workspace."""

    id: uuid.UUID
    name: str
    role: str
    notes: str | None

    model_config = {"from_attributes": True}


class CaseDocumentResponse(BaseModel):
    """Private uploaded document summary (file_key kept internal unless streamed)."""

    id: uuid.UUID
    case_id: uuid.UUID
    case_doc_type: str
    title: str
    original_filename: str
    mime_type: str
    file_size_bytes: int
    page_count: int | None
    ocr_used: bool
    ocr_confidence: float | None
    extraction_warnings: list[str] | None
    document_date: date | None
    source_label: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CaseFactResponse(BaseModel):
    """Categorized fact distinguishing user-alleged vs document-established vs court findings."""

    id: uuid.UUID
    case_id: uuid.UUID
    source_document_id: uuid.UUID | None
    page_number: int | None
    fact_category: str
    fact_text: str
    source_quote: str | None
    verified_by_user: bool
    user_note: str | None

    model_config = {"from_attributes": True}


class CaseFactUpdateRequest(BaseModel):
    """User edit/confirmation for an extracted case fact."""

    fact_category: FactCategory | None = None
    fact_text: str | None = Field(default=None, min_length=3)
    verified_by_user: bool | None = None
    user_note: str | None = None


class CaseIssueResponse(BaseModel):
    """Detected legal/procedural issue with missing facts listed honestly."""

    id: uuid.UUID
    case_id: uuid.UUID
    source_document_id: uuid.UUID | None
    issue_type: str
    title: str
    description: str
    applicable_provisions: list[str] | None
    missing_facts: list[str] | None
    severity: str

    model_config = {"from_attributes": True}


class CaseEventResponse(BaseModel):
    """Chronological timeline entry with explicit verification status."""

    id: uuid.UUID
    case_id: uuid.UUID
    source_document_id: uuid.UUID | None
    page_number: int | None
    event_date: date | None
    date_label: str
    event_type: str
    title: str
    description: str
    verification_status: str

    model_config = {"from_attributes": True}


class CaseEventUpdateRequest(BaseModel):
    """Owner correction/confirmation for a timeline event."""

    verification_status: TimelineVerificationStatus | None = None
    event_date: date | None = None
    title: str | None = Field(default=None, min_length=2, max_length=300)


class CaseEvidenceResponse(BaseModel):
    """Evidence inventory item."""

    id: uuid.UUID
    case_id: uuid.UUID
    case_document_id: uuid.UUID | None
    title: str
    evidence_type: str
    document_date: date | None
    source_party: str | None
    relevant_pages: str | None
    legal_issue_supported: str | None
    evidence_status: str
    notes: str | None

    model_config = {"from_attributes": True}


class CaseEvidenceUpdateRequest(BaseModel):
    """Owner update for an evidence item."""

    evidence_status: EvidenceStatus | None = None
    notes: str | None = None


class CaseAnalysisResponse(BaseModel):
    """Latest structured case understanding summary."""

    id: uuid.UUID
    case_id: uuid.UUID
    status: str
    criminal_regime: str | None
    applicable_codes_json: list[str] | None
    claims_json: list[str] | None
    defences_json: list[str] | None
    relief_requested_json: list[str] | None
    missing_information_json: list[str] | None
    summary_text: str
    analysis_warnings_json: list[str] | None
    created_at: datetime

    model_config = {"from_attributes": True}


class CaseSummaryResponse(BaseModel):
    """Summary card for owner's private cases list."""

    id: uuid.UUID
    owner_id: uuid.UUID
    title: str
    category: str
    user_role: str
    court_name: str | None
    state: str | None
    case_number: str | None
    current_stage: str | None
    incident_date: date | None
    filing_date: date | None
    summary: str | None
    relief_sought: str | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PaginatedCasesResponse(BaseModel):
    """Paginated owner-isolated case workspace list."""

    items: list[CaseSummaryResponse]
    total: int
    page: int
    page_size: int


class CaseDetailResponse(BaseModel):
    """Complete private case workspace view."""

    case: CaseSummaryResponse
    parties: list[CasePartyResponse]
    documents: list[CaseDocumentResponse]
    facts: list[CaseFactResponse]
    issues: list[CaseIssueResponse]
    events: list[CaseEventResponse]
    evidence: list[CaseEvidenceResponse]
    latest_analysis: CaseAnalysisResponse | None
