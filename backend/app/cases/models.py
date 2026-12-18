"""SQLAlchemy models for strictly owner-isolated private case workspaces."""

import uuid
from datetime import date
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class CaseCategory(StrEnum):
    """Supported Indian legal matter categories."""

    CRIMINAL = "criminal"
    CIVIL = "civil"
    CONSTITUTIONAL = "constitutional"
    CORPORATE = "corporate"
    FAMILY = "family"
    PROPERTY = "property"
    CONSUMER = "consumer"
    LABOUR = "labour"
    TAXATION = "taxation"
    OTHER = "other"


class CaseDocType(StrEnum):
    """Types of private uploaded case documents."""

    FIR = "fir"
    COMPLAINT = "complaint"
    CHARGE_SHEET = "charge_sheet"
    BAIL_APPLICATION = "bail_application"
    PETITION = "petition"
    WRITTEN_STATEMENT = "written_statement"
    AFFIDAVIT = "affidavit"
    CONTRACT = "contract"
    PROPERTY_RECORD = "property_record"
    LEGAL_NOTICE = "legal_notice"
    COURT_ORDER = "court_order"
    JUDGMENT = "judgment"
    BANK_STATEMENT = "bank_statement"
    CORRESPONDENCE = "correspondence"
    WITNESS_STATEMENT = "witness_statement"
    MEDICAL_RECORD = "medical_record"
    PHOTOGRAPH = "photograph"
    OTHER = "other"


class FactCategory(StrEnum):
    """Epistemic separation of alleged vs established vs court-found vs disputed facts."""

    USER_ALLEGED = "user_alleged"
    DOCUMENT_ESTABLISHED = "document_established"
    COURT_FOUND = "court_found"
    DISPUTED = "disputed"


class TimelineVerificationStatus(StrEnum):
    """Chronology date verification discipline."""

    CONFIRMED = "confirmed"
    POTENTIAL = "potential"
    REQUIRES_ADVOCATE_REVIEW = "requires_advocate_review"


class EvidenceStatus(StrEnum):
    """Inventory status of each evidence item."""

    UPLOADED = "uploaded"
    MISSING = "missing"
    NEEDS_VERIFICATION = "needs_verification"
    POTENTIALLY_RELEVANT = "potentially_relevant"
    CONTRADICTORY = "contradictory"
    REQUIRES_ADVOCATE_REVIEW = "requires_advocate_review"


class CaseWorkspace(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Private user case workspace strictly filtered by owner_id and protected by RLS."""

    __tablename__ = "cases"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    category: Mapped[str] = mapped_column(
        String(64), nullable=False, default=CaseCategory.CIVIL.value, index=True
    )
    user_role: Mapped[str] = mapped_column(String(64), nullable=False, default="petitioner")
    court_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    case_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    current_stage: Mapped[str | None] = mapped_column(String(128), nullable=True)
    incident_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    filing_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    relief_sought: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active", index=True)

    parties: Mapped[list["CaseParty"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    documents: Mapped[list["CaseDocument"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CaseDocument.created_at.desc()",
    )
    facts: Mapped[list["CaseFact"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    issues: Mapped[list["CaseIssue"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    events: Mapped[list["CaseEvent"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CaseEvent.event_date.asc()",
    )
    evidence_items: Mapped[list["CaseEvidence"]] = relationship(
        back_populates="case", cascade="all, delete-orphan"
    )
    analyses: Mapped[list["CaseAnalysis"]] = relationship(
        back_populates="case",
        cascade="all, delete-orphan",
        order_by="CaseAnalysis.created_at.desc()",
    )


class CaseParty(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Named party involved in a private case workspace."""

    __tablename__ = "case_parties"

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
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(64), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped[CaseWorkspace] = relationship(back_populates="parties")


class CaseDocument(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Uploaded confidential case document isolated inside private ObjectStorage prefix."""

    __tablename__ = "case_documents"
    __table_args__ = (UniqueConstraint("case_id", "sha256", name="uq_case_doc_sha256"),)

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
    case_doc_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    extracted_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    ocr_used: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ocr_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    extraction_warnings: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_label: Mapped[str | None] = mapped_column(String(255), nullable=True)

    case: Mapped[CaseWorkspace] = relationship(back_populates="documents")


class CaseFact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Extracted fact tagged as user_alleged, document_established, court_found, or disputed."""

    __tablename__ = "case_facts"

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
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fact_category: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    fact_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by_user: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    user_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped[CaseWorkspace] = relationship(back_populates="facts")


class CaseIssue(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Detected legal or procedural issue linked to source material and missing facts."""

    __tablename__ = "case_issues"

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
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    issue_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    applicable_provisions: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    missing_facts: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")

    case: Mapped[CaseWorkspace] = relationship(back_populates="issues")


class CaseEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Chronological timeline event with verification classification."""

    __tablename__ = "case_events"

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
    source_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    event_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    date_label: Mapped[str] = mapped_column(String(128), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=TimelineVerificationStatus.REQUIRES_ADVOCATE_REVIEW.value,
        index=True,
    )

    case: Mapped[CaseWorkspace] = relationship(back_populates="events")


class CaseEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Evidence inventory item tracking uploaded, missing, or contradictory records."""

    __tablename__ = "case_evidence"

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
    case_document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("case_documents.id", ondelete="SET NULL"),
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    evidence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    document_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    source_party: Mapped[str | None] = mapped_column(String(255), nullable=True)
    relevant_pages: Mapped[str | None] = mapped_column(String(64), nullable=True)
    legal_issue_supported: Mapped[str | None] = mapped_column(String(300), nullable=True)
    evidence_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=EvidenceStatus.NEEDS_VERIFICATION.value, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    case: Mapped[CaseWorkspace] = relationship(back_populates="evidence_items")


class CaseAnalysis(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Persisted snapshot of structured case analysis separating claims, defences & gaps."""

    __tablename__ = "analyses"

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
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    criminal_regime: Mapped[str | None] = mapped_column(String(64), nullable=True)
    applicable_codes_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    claims_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    defences_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    relief_requested_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    missing_information_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    summary_text: Mapped[str] = mapped_column(Text, nullable=False)
    analysis_warnings_json: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    extra_metadata_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    case: Mapped[CaseWorkspace] = relationship(back_populates="analyses")
