"""Pydantic schemas for owner-isolated PDF case reports."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.reports.models import ReportType


class CreateReportRequest(BaseModel):
    """Request to generate one of the 7 BharatLaw AI PDF templates."""

    report_type: ReportType = ReportType.COMPLETE_LITIGATION_INTELLIGENCE
    language: str = Field(default="en", min_length=2, max_length=16)


class CaseReportResponse(BaseModel):
    """Serialized case PDF report status and metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    report_type: str
    title: str
    language: str
    status: str
    sha256: str | None = None
    file_size_bytes: int | None = None
    page_count: int | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime
