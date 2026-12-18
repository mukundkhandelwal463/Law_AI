"""SQLAlchemy models for owner-isolated similar cases, strategies & deterministic exposure."""

import uuid
from datetime import date
from enum import StrEnum
from typing import Any

from sqlalchemy import Date, Float, ForeignKey, String, Text, Uuid
from sqlalchemy.dialects.sqlite import JSON as SQLITE_JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.judgments.models import Judgment


class OutcomeBucket(StrEnum):
    """Balanced classification of comparable precedents relative to user's side."""

    FAVOURABLE = "favourable"
    UNFAVOURABLE = "unfavourable"
    MIXED = "mixed"


class StrengthLabel(StrEnum):
    """Qualitative evidentiary/legal support levels (never win percentages)."""

    STRONGLY_SUPPORTED = "strongly_supported"
    MODERATELY_SUPPORTED = "moderately_supported"
    INSUFFICIENT_INFORMATION = "insufficient_information"
    SIGNIFICANT_ADVERSE_ISSUES = "significant_adverse_issues"


_ = SQLITE_JSON  # JSON compiles cleanly across SQLite and PostgreSQL


class SimilarCaseResult(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Balanced comparable precedent record isolated per owner_id."""

    __tablename__ = "similar_case_results"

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
    judgment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("judgments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    outcome_bucket: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    similarities: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    differences: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    arguments_accepted: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    arguments_rejected: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    relevant_paragraphs: Mapped[list[int]] = mapped_column(JSON, nullable=False, default=list)
    subsequent_treatment_summary: Mapped[str | None] = mapped_column(String(500), nullable=True)

    judgment: Mapped[Judgment] = relationship()


class CaseStrategyAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Lawful multi-option litigation/settlement strategy and qualitative strength report."""

    __tablename__ = "case_strategies"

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
    qualitative_strength: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    strength_factors_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, nullable=False, default=dict
    )
    strategies_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    safety_notice: Mapped[str] = mapped_column(Text, nullable=False)


class CaseExposureAssessment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Deterministic rule-based penalty, civil exposure, and remedies assessment."""

    __tablename__ = "case_exposure_assessments"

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
    applicable_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    criminal_regime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    statutory_exposures_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    minimum_exposure_summary: Mapped[str] = mapped_column(Text, nullable=False)
    historical_outcomes_summary: Mapped[str] = mapped_column(Text, nullable=False)
    maximum_exposure_summary: Mapped[str] = mapped_column(Text, nullable=False)
    civil_exposure_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    remedies_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    calculation_notes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
