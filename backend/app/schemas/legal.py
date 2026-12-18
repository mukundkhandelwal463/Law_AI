"""Pydantic v2 schemas for Constitution, Central/State Acts, versions, and amendments."""

import uuid
from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.legal.models import ActKind, ActStatus, JurisdictionLevel, ProvisionKind


class ProvisionVersionResponse(BaseModel):
    """Historical or current version of a constitutional Article or statutory provision."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provision_id: uuid.UUID
    version_number: int
    text: str
    effective_from: date | None
    effective_to: date | None
    amended_by_document_id: uuid.UUID | None
    change_note: str | None
    status: str
    penalty_metadata: dict[str, Any] | None


class ResolvedProvisionResponse(BaseModel):
    """Provision node paired with the resolved version for an optional query date."""

    id: uuid.UUID
    act_id: uuid.UUID
    kind: ProvisionKind
    number: str
    heading: str
    parent_id: uuid.UUID | None
    sort_order: int
    historical_status: str
    date_warning: str | None
    resolved_version: ProvisionVersionResponse | None


class ProvisionHistoryResponse(BaseModel):
    """All recorded historical versions of a provision."""

    id: uuid.UUID
    act_id: uuid.UUID
    kind: ProvisionKind
    number: str
    heading: str
    versions: list[ProvisionVersionResponse]


class ProvisionComparisonResponse(BaseModel):
    """Side-by-side comparison of a provision across two dates."""

    provision_id: uuid.UUID
    number: str
    heading: str
    from_date: date
    to_date: date
    from_resolution: ResolvedProvisionResponse
    to_resolution: ResolvedProvisionResponse
    text_changed: bool


class AmendmentResponse(BaseModel):
    """Recorded amendment affecting an Act or the Constitution."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    target_act_id: uuid.UUID
    amending_document_id: uuid.UUID | None
    title: str
    amending_act_number: str | None
    enactment_date: date | None
    commencement_date: date | None
    summary: str | None
    affected_provisions: list[str] | None
    created_at: datetime


class PaginatedAmendmentsResponse(BaseModel):
    """Paginated amendments list."""

    items: list[AmendmentResponse]
    total: int
    page: int
    page_size: int


class NotificationResponse(BaseModel):
    """Official Gazette notification metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    act_id: uuid.UUID | None
    notification_number: str
    title: str
    issued_by: str
    publication_date: date | None
    effective_date: date | None
    summary: str | None
    official_url: str | None


class ActSummaryResponse(BaseModel):
    """Summary metadata for the Constitution or an Act."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID | None
    short_title: str
    act_number: str | None
    year: int
    kind: ActKind
    jurisdiction: JurisdictionLevel
    state: str | None
    enactment_date: date | None
    assent_date: date | None
    publication_date: date | None
    commencement_date: date | None
    repeal_date: date | None
    official_source_url: str | None
    status: ActStatus


class PaginatedActsResponse(BaseModel):
    """Paginated legislation listing."""

    items: list[ActSummaryResponse]
    total: int
    page: int
    page_size: int


class ActDetailResponse(BaseModel):
    """Detailed Act view with date-resolved provisions, amendments, and notifications."""

    act: ActSummaryResponse
    as_of_date: date | None
    provisions: list[ResolvedProvisionResponse]
    amendments: list[AmendmentResponse]
    notifications: list[NotificationResponse]


class ActVersionHistoryResponse(BaseModel):
    """Full historical version timeline across all provisions of an Act."""

    act: ActSummaryResponse
    provisions: list[ProvisionHistoryResponse]
    amendments: list[AmendmentResponse]


class ConstitutionArticleDetailResponse(BaseModel):
    """Article-level Constitution lookup with version history and amendments."""

    act: ActSummaryResponse
    as_of_date: date | None
    article: ResolvedProvisionResponse
    all_versions: list[ProvisionVersionResponse]
    amendments: list[AmendmentResponse]


class CriminalCodeCheckResponse(BaseModel):
    """Deterministic criminal law regime check (1 July 2024 transition)."""

    event_date: date | None
    regime: str
    applicable_codes: list[str]
    superseded_codes: list[str]
    transition_date: date
    guidance: str
    requires_event_date: bool


class ActCreateRequest(BaseModel):
    """Create a Constitution or Act record."""

    short_title: str = Field(min_length=2, max_length=300)
    act_number: str | None = Field(default=None, max_length=64)
    year: int = Field(ge=1800, le=2100)
    kind: ActKind = ActKind.CENTRAL_ACT
    jurisdiction: JurisdictionLevel = JurisdictionLevel.CENTRAL
    state: str | None = Field(default=None, max_length=100)
    enactment_date: date | None = None
    assent_date: date | None = None
    publication_date: date | None = None
    commencement_date: date | None = None
    repeal_date: date | None = None
    official_source_url: str | None = Field(default=None, max_length=1000)
    status: ActStatus = ActStatus.PUBLISHED
    document_id: uuid.UUID | None = None


class ParseDocumentToActRequest(BaseModel):
    """Parse an approved Document into structured Act and Provision rows."""

    short_title: str = Field(min_length=2, max_length=300)
    act_number: str | None = Field(default=None, max_length=64)
    year: int = Field(ge=1800, le=2100)
    kind: ActKind = ActKind.CENTRAL_ACT
    jurisdiction: JurisdictionLevel = JurisdictionLevel.CENTRAL
    state: str | None = Field(default=None, max_length=100)
    commencement_date: date | None = None
    repeal_date: date | None = None
    official_source_url: str | None = Field(default=None, max_length=1000)
    publish: bool = True


class ParseDocumentToActResponse(BaseModel):
    """Result of parsing an approved Document into structured provisions."""

    act: ActSummaryResponse
    provisions_created: int
    warnings: list[str]


class ProvisionCreateRequest(BaseModel):
    """Create a structured provision and its initial version."""

    kind: ProvisionKind = ProvisionKind.SECTION
    number: str = Field(min_length=1, max_length=64)
    heading: str = Field(min_length=1, max_length=500)
    text: str = Field(min_length=1)
    effective_from: date | None = None
    effective_to: date | None = None
    parent_id: uuid.UUID | None = None
    sort_order: int = 0
    change_note: str | None = None
    penalty_metadata: dict[str, Any] | None = None


class ProvisionVersionCreateRequest(BaseModel):
    """Append a new historical/amending version to an existing provision."""

    text: str = Field(min_length=1)
    effective_from: date
    effective_to: date | None = None
    amended_by_document_id: uuid.UUID | None = None
    change_note: str | None = None
    penalty_metadata: dict[str, Any] | None = None


class AmendmentCreateRequest(BaseModel):
    """Create an Amendment record linked to a target Act."""

    target_act_id: uuid.UUID
    title: str = Field(min_length=2, max_length=300)
    amending_act_number: str | None = Field(default=None, max_length=64)
    enactment_date: date | None = None
    commencement_date: date | None = None
    summary: str | None = None
    affected_provisions: list[str] | None = None
    amending_document_id: uuid.UUID | None = None


class NotificationCreateRequest(BaseModel):
    """Create a Gazette notification record."""

    act_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    notification_number: str = Field(min_length=2, max_length=128)
    title: str = Field(min_length=2, max_length=400)
    issued_by: str = Field(min_length=2, max_length=200)
    publication_date: date | None = None
    effective_date: date | None = None
    summary: str | None = None
    official_url: str | None = Field(default=None, max_length=1000)
