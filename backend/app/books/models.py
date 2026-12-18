"""SQLAlchemy models for licence-gated legal books, editions, chapters, and research papers."""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.ingestion.models import AuthorityLevel


class BookSubject(StrEnum):
    """Subject categories for secondary Indian legal texts and commentaries."""

    CONSTITUTIONAL_LAW = "constitutional_law"
    CRIMINAL_LAW = "criminal_law"
    CIVIL_LAW = "civil_law"
    EVIDENCE_LAW = "evidence_law"
    CORPORATE_LAW = "corporate_law"
    FAMILY_LAW = "family_law"
    ADMINISTRATIVE_LAW = "administrative_law"
    JURISPRUDENCE = "jurisprudence"
    LEGAL_COMMENTARY = "legal_commentary"
    CASE_LAW_BOOK = "case_law_book"
    ACADEMIC_RESEARCH = "academic_research"


class LicenceType(StrEnum):
    """Copyright / permission categories gating full-text ingestion."""

    PUBLISHER_LICENCE = "publisher_licence"
    AUTHOR_PERMISSION = "author_permission"
    OPEN_ACCESS_CC = "open_access_cc"
    PUBLIC_DOMAIN = "public_domain"
    FAIR_DEALING_EXCERPT = "fair_dealing_excerpt"
    RESTRICTED_METADATA_ONLY = "restricted_metadata_only"


OPEN_LICENCE_TYPES: frozenset[str] = frozenset(
    {
        LicenceType.OPEN_ACCESS_CC.value,
        LicenceType.PUBLIC_DOMAIN.value,
    }
)


class BookStatus(StrEnum):
    """Publication state of secondary works (`metadata_only` keeps full text blocked)."""

    METADATA_ONLY = "metadata_only"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    PUBLISHED = "published"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"


class Book(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Secondary legal textbook, commentary, or casebook metadata record."""

    __tablename__ = "books"

    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    authors: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    publisher: Mapped[str | None] = mapped_column(String(300), nullable=True)
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    subject_category: Mapped[str] = mapped_column(
        String(64), nullable=False, default=BookSubject.LEGAL_COMMENTARY.value, index=True
    )
    language: Mapped[str] = mapped_column(String(16), nullable=False, default="en")
    source_type: Mapped[str] = mapped_column(String(32), nullable=False, default="book")
    authority_level: Mapped[str] = mapped_column(
        String(16), nullable=False, default=AuthorityLevel.SECONDARY.value, index=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=BookStatus.METADATA_ONLY.value, index=True
    )

    editions: Mapped[list["BookEdition"]] = relationship(
        back_populates="book",
        cascade="all, delete-orphan",
        order_by="BookEdition.publication_year.desc()",
    )


class BookEdition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Specific published edition of a legal book with publication & verification dates."""

    __tablename__ = "book_editions"

    book_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("books.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    edition_label: Mapped[str] = mapped_column(String(128), nullable=False)
    publication_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    publication_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_verified_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    isbn: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_current_edition: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    ingest_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=BookStatus.METADATA_ONLY.value, index=True
    )

    book: Mapped[Book] = relationship(back_populates="editions")
    licences: Mapped[list["BookLicence"]] = relationship(
        back_populates="edition",
        cascade="all, delete-orphan",
        order_by="BookLicence.created_at.desc()",
    )
    chapters: Mapped[list["BookChapter"]] = relationship(
        back_populates="edition",
        cascade="all, delete-orphan",
        order_by="BookChapter.chapter_number.asc()",
    )


class BookLicence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Recorded copyright licence or permission proof required prior to book ingestion."""

    __tablename__ = "book_licences"

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("book_editions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    licence_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    holder_name: Mapped[str] = mapped_column(String(300), nullable=False)
    permission_document_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    permission_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    permission_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    redistributable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    approved_for_ingestion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    verified_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)

    edition: Mapped[BookEdition] = relationship(back_populates="licences")


class BookChapter(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Chapter-aware structured passage storage preserving book edition and page numbers."""

    __tablename__ = "book_chapters"

    edition_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("book_editions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    chapter_number: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    chapter_title: Mapped[str] = mapped_column(String(500), nullable=False)
    section_heading: Mapped[str | None] = mapped_column(String(500), nullable=True)
    page_from: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_to: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    edition: Mapped[BookEdition] = relationship(back_populates="chapters")


class AcademicPublication(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Journal article or research paper subject to identical licence & secondary gating."""

    __tablename__ = "academic_publications"

    document_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False, index=True)
    authors: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    journal_or_venue: Mapped[str] = mapped_column(String(300), nullable=False)
    publication_year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    doi_or_identifier: Mapped[str | None] = mapped_column(String(128), nullable=True)
    subject_category: Mapped[str] = mapped_column(
        String(64), nullable=False, default=BookSubject.ACADEMIC_RESEARCH.value, index=True
    )
    licence_type: Mapped[str] = mapped_column(String(64), nullable=False)
    permission_document_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    approved_for_ingestion: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, index=True
    )
    authority_level: Mapped[str] = mapped_column(
        String(16), nullable=False, default=AuthorityLevel.SECONDARY.value, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=BookStatus.METADATA_ONLY.value, index=True
    )
