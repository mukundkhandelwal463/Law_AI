"""SQLAlchemy models for owner-isolated PDF legal intelligence reports."""

import uuid
from enum import StrEnum

from sqlalchemy import ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ReportType(StrEnum):
    """Seven structured BharatLaw AI professional report types."""

    COMPLETE_CASE_ANALYSIS = "complete_case_analysis"
    SIMILAR_JUDGMENT_RESEARCH = "similar_judgment_research"
    RISK_AND_PENALTY = "risk_and_penalty"
    LEGAL_STRATEGY = "legal_strategy"
    EVIDENCE_GAP = "evidence_gap"
    ADVOCATE_PREPARATION = "advocate_preparation"
    COMPLETE_LITIGATION_INTELLIGENCE = "complete_litigation_intelligence"


class ReportStatus(StrEnum):
    """Async / synchronous generation lifecycle state."""

    QUEUED = "queued"
    GENERATING = "generating"
    COMPLETED = "completed"
    FAILED = "failed"


class CaseReport(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Owner-isolated generated PDF report persisted safely inside private ObjectStorage."""

    __tablename__ = "case_reports"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("cases.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    report_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=ReportStatus.QUEUED.value, index=True
    )
    file_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
