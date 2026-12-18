"""Pydantic v2 schemas for licensed legal books, editions, chapters, and academic papers."""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from app.books.models import BookSubject, LicenceType


class CreateBookRequest(BaseModel):
    """Create a Book and its initial Edition strictly as secondary metadata."""

    title: str = Field(min_length=2, max_length=500)
    authors: list[str] = Field(min_length=1)
    publisher: str | None = Field(default=None, max_length=300)
    isbn: str | None = Field(default=None, max_length=32)
    subject_category: BookSubject = BookSubject.LEGAL_COMMENTARY
    language: str = Field(default="en", min_length=2, max_length=16)
    source_type: str = Field(default="book")
    description: str | None = None
    edition_label: str = Field(default="1st Edition", min_length=1, max_length=128)
    publication_year: int = Field(ge=1800, le=2100)
    publication_date: date | None = None
    last_verified_date: date | None = None
    is_current_edition: bool = True


class BookLicenceResponse(BaseModel):
    """Recorded copyright permission / open-licence metadata for a book edition."""

    id: uuid.UUID
    edition_id: uuid.UUID
    licence_type: str
    holder_name: str
    permission_document_key: str | None
    permission_note: str | None
    redistributable: bool
    approved_for_ingestion: bool
    verified_at: datetime | None
    valid_until: date | None

    model_config = {"from_attributes": True}


class BookChapterResponse(BaseModel):
    """Published chapter record preserving page ranges."""

    id: uuid.UUID
    edition_id: uuid.UUID
    chapter_number: int
    chapter_title: str
    section_heading: str | None
    page_from: int | None
    page_to: int | None
    text: str

    model_config = {"from_attributes": True}


class BookEditionSummaryResponse(BaseModel):
    """Book edition metadata, licence gate status, and publication state."""

    id: uuid.UUID
    book_id: uuid.UUID
    document_id: uuid.UUID | None
    edition_label: str
    publication_year: int
    publication_date: date | None
    last_verified_date: date | None
    isbn: str | None
    is_current_edition: bool
    ingest_status: str
    licences: list[BookLicenceResponse] = Field(default_factory=list)
    chapters_count: int = 0


class BookSummaryResponse(BaseModel):
    """Secondary legal book listing card."""

    id: uuid.UUID
    title: str
    authors: list[str]
    publisher: str | None
    isbn: str | None
    subject_category: str
    language: str
    source_type: str
    authority_level: str
    description: str | None
    status: str
    editions: list[BookEditionSummaryResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PaginatedBooksResponse(BaseModel):
    """Paginated secondary legal books catalog."""

    items: list[BookSummaryResponse]
    total: int
    page: int
    page_size: int


class BookDetailResponse(BaseModel):
    """Full book metadata with editions, licence proofs, and published chapters only."""

    book: BookSummaryResponse
    published_chapters: list[BookChapterResponse] = Field(default_factory=list)


class BooksSearchRequest(BaseModel):
    """Search secondary books, commentaries, and academic research papers only."""

    query: str = Field(min_length=1, max_length=1000)
    source_type: str | None = None
    top_k: int = Field(default=10, ge=1, le=25)


class BookPublishResponse(BaseModel):
    """Result of publishing & indexing a licensed book edition."""

    edition: BookEditionSummaryResponse
    chunks_indexed: int


class AcademicPublicationResponse(BaseModel):
    """Academic publication / journal record labeled strictly secondary."""

    id: uuid.UUID
    document_id: uuid.UUID | None
    title: str
    authors: list[str]
    journal_or_venue: str
    publication_year: int
    doi_or_identifier: str | None
    subject_category: str
    licence_type: str
    permission_document_key: str | None
    approved_for_ingestion: bool
    authority_level: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class PaginatedAcademicResponse(BaseModel):
    """Paginated academic publications listing."""

    items: list[AcademicPublicationResponse]
    total: int
    page: int
    page_size: int


class CreateBookResponse(BaseModel):
    """Response when creating a new book + edition."""

    book: BookSummaryResponse
    edition: BookEditionSummaryResponse


class AcademicPaperFormInput(BaseModel):
    """Validated metadata options for creating academic publications."""

    title: str
    journal_or_venue: str
    publication_year: int
    licence_type: LicenceType
