"""SQLAlchemy models for courts, judgments, paragraphs, citations, treatments, and imports."""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import JSON, Date, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CourtLevel(StrEnum):
    """Hierarchy of Indian courts and statutory tribunals."""

    SUPREME_COURT = "supreme_court"
    HIGH_COURT = "high_court"
    DISTRICT_COURT = "district_court"
    TRIBUNAL = "tribunal"


class JudgmentRecordType(StrEnum):
    """Type of judicial order or judgment."""

    FINAL_JUDGMENT = "final_judgment"
    INTERIM_ORDER = "interim_order"
    DAILY_ORDER = "daily_order"


class TreatmentRelation(StrEnum):
    """Precedent treatment relations recorded strictly from verified sources."""

    FOLLOWED = "followed"
    DISTINGUISHED = "distinguished"
    OVERRULED = "overruled"
    REVERSED = "reversed"
    AFFIRMED = "affirmed"
    REFERRED_TO_LARGER_BENCH = "referred_to_larger_bench"
    APPLIED = "applied"
    CONSIDERED = "considered"
    NOT_FOLLOWED = "not_followed"


class Court(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Indian court or tribunal metadata with binding precedent scope."""

    __tablename__ = "courts"

    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    short_code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    level: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    official_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    binding_scope: Mapped[str] = mapped_column(String(255), nullable=False)

    judgments: Mapped[list["Judgment"]] = relationship(back_populates="court")


class Judgment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Structured judicial decision linked to a verified Document record."""

    __tablename__ = "judgments"

    document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
        index=True,
    )
    court_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("courts.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    record_type: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=JudgmentRecordType.FINAL_JUDGMENT.value,
        index=True,
    )
    case_title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    case_number: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    neutral_citation: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    reported_citation: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    bench: Mapped[str | None] = mapped_column(String(255), nullable=True)
    judges: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    decision_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    disposal: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    acts_referenced: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    sections_referenced: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    articles_referenced: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    external_record_key: Mapped[str | None] = mapped_column(
        String(500), unique=True, nullable=True, index=True
    )
    attribution: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="in_review", index=True
    )
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    court: Mapped[Court] = relationship(back_populates="judgments")
    paragraphs: Mapped[list["JudgmentParagraph"]] = relationship(
        back_populates="judgment", cascade="all, delete-orphan"
    )


class JudgmentParagraph(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Numbered paragraph inside a judgment enabling exact paragraph citations."""

    __tablename__ = "judgment_paragraphs"

    judgment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("judgments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    para_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    judgment: Mapped[Judgment] = relationship(back_populates="paragraphs")


class LegalCitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Directed citation from one legal document to another document or provision."""

    __tablename__ = "citations"

    from_document_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    to_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    to_provision_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("provisions.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    cited_label: Mapped[str] = mapped_column(String(300), nullable=False)
    para_number: Mapped[int | None] = mapped_column(Integer, nullable=True)


class PrecedentTreatment(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Verified subsequent judicial treatment of an earlier judgment."""

    __tablename__ = "treatments"

    judgment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("judgments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    earlier_judgment_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("judgments.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    relation: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    evidence_para: Mapped[int] = mapped_column(Integer, nullable=False)
    evidence_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportCheckpoint(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Resumable cursor state for batch archive importers (e.g., AWS SC dataset)."""

    __tablename__ = "import_checkpoints"

    source_name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    year_filter: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    last_cursor: Mapped[str | None] = mapped_column(String(500), nullable=True)
    processed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="running")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
