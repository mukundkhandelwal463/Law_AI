"""API endpoints for licence-gated legal books, commentaries, and academic publications."""

import uuid
from dataclasses import asdict
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.auth.models import User, UserRole
from app.books.models import Book, BookEdition, BookStatus, BookSubject, LicenceType
from app.books.service import (
    create_academic_publication,
    create_book_with_edition,
    get_book_detail,
    ingest_edition_content,
    list_academic_publications,
    list_books,
    prepare_edition_for_publish,
    record_edition_licence,
)
from app.core.adapters import EmbeddingProvider, ObjectStorage, RerankProvider, VectorStore
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, DocumentType
from app.ingestion.ocr import OCREngine
from app.ingestion.service import get_object_storage, get_ocr_engine
from app.rag.embeddings import get_embedding_provider
from app.rag.indexer import reindex_document
from app.rag.keyword_search import SqlKeywordSearch
from app.rag.reranker import get_rerank_provider
from app.rag.retriever import retrieve_hybrid
from app.rag.vector_store import get_vector_store
from app.schemas.books import (
    AcademicPublicationResponse,
    BookChapterResponse,
    BookDetailResponse,
    BookEditionSummaryResponse,
    BookLicenceResponse,
    BookPublishResponse,
    BooksSearchRequest,
    BookSummaryResponse,
    CreateBookRequest,
    CreateBookResponse,
    PaginatedAcademicResponse,
    PaginatedBooksResponse,
)
from app.schemas.retrieval import (
    LegalSearchResponse,
    QueryAnalysisResponse,
    RetrievalHitResponse,
)

books_public_router = APIRouter(tags=["books-library"])
books_admin_router = APIRouter(prefix="/admin", tags=["admin-books"])

REVIEWER_ROLES = (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _embedder_dep(settings: Annotated[Settings, Depends(get_settings)]) -> EmbeddingProvider:
    return get_embedding_provider(settings)


def _vector_dep(settings: Annotated[Settings, Depends(get_settings)]) -> VectorStore:
    return get_vector_store(settings)


def _reranker_dep(settings: Annotated[Settings, Depends(get_settings)]) -> RerankProvider:
    return get_rerank_provider(settings)


def _serialize_edition(ed: BookEdition) -> BookEditionSummaryResponse:
    return BookEditionSummaryResponse(
        id=ed.id,
        book_id=ed.book_id,
        document_id=ed.document_id,
        edition_label=ed.edition_label,
        publication_year=ed.publication_year,
        publication_date=ed.publication_date,
        last_verified_date=ed.last_verified_date,
        isbn=ed.isbn,
        is_current_edition=ed.is_current_edition,
        ingest_status=ed.ingest_status,
        licences=[BookLicenceResponse.model_validate(lic) for lic in ed.licences],
        chapters_count=len(getattr(ed, "chapters", []) or []),
    )


def _serialize_book(book: Book) -> BookSummaryResponse:
    return BookSummaryResponse(
        id=book.id,
        title=book.title,
        authors=list(book.authors or []),
        publisher=book.publisher,
        isbn=book.isbn,
        subject_category=book.subject_category,
        language=book.language,
        source_type=book.source_type,
        authority_level=book.authority_level,
        description=book.description,
        status=book.status,
        editions=[_serialize_edition(ed) for ed in book.editions],
        created_at=book.created_at,
        updated_at=book.updated_at,
    )


@books_public_router.get(
    "/books",
    response_model=PaginatedBooksResponse,
    summary="List secondary legal books & commentaries with edition and licence status",
)
def get_books_catalog(
    db: Annotated[Session, Depends(get_db)],
    subject_category: str | None = Query(default=None),
    query: str | None = Query(default=None),
    year: int | None = Query(default=None),
    include_metadata_only: bool = Query(default=True),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedBooksResponse:
    """List secondary legal works; copyrighted unpermitted works appear as metadata_only."""
    items, total = list_books(
        db,
        subject_category=subject_category,
        query=query,
        year=year,
        include_metadata_only=include_metadata_only,
        page=page,
        page_size=page_size,
    )
    return PaginatedBooksResponse(
        items=[_serialize_book(b) for b in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@books_public_router.get(
    "/books/{book_id}",
    response_model=BookDetailResponse,
    summary="View book edition metadata, licence records, and published chapters",
)
def get_book_by_id(
    book_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> BookDetailResponse:
    """Return book details; chapters are hidden unless edition status is approved/published."""
    book = get_book_detail(db, book_id)
    published_chapters: list[BookChapterResponse] = []
    for ed in book.editions:
        if ed.ingest_status in SEARCHABLE_DOCUMENT_STATUSES:
            for ch in ed.chapters:
                published_chapters.append(BookChapterResponse.model_validate(ch))
    return BookDetailResponse(
        book=_serialize_book(book),
        published_chapters=published_chapters,
    )


@books_public_router.post(
    "/books/search",
    response_model=LegalSearchResponse,
    summary="Hybrid search strictly within published secondary books, commentaries, and papers",
)
async def search_secondary_books(
    payload: BooksSearchRequest,
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
    reranker: Annotated[RerankProvider, Depends(_reranker_dep)],
) -> LegalSearchResponse:
    """Search secondary books & papers only (never mixes primary Acts/judgments)."""
    allowed_source = payload.source_type
    if allowed_source not in (
        DocumentType.BOOK.value,
        DocumentType.COMMENTARY.value,
        DocumentType.ACADEMIC_PAPER.value,
    ):
        allowed_source = None

    outcome = await retrieve_hybrid(
        db,
        query=payload.query,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=SqlKeywordSearch(db),
        reranker=reranker,
        source_type=allowed_source,
        authority_level="secondary",
        top_k=payload.top_k,
    )
    return LegalSearchResponse(
        analysis=QueryAnalysisResponse(**asdict(outcome.analysis)),
        hits=[RetrievalHitResponse(**asdict(h)) for h in outcome.hits],
        warnings=[
            *outcome.warnings,
            "Secondary commentary results are explanatory only and do not override primary law.",
        ],
    )


@books_public_router.get(
    "/academic-publications",
    response_model=PaginatedAcademicResponse,
    summary="List legal academic journals and research publications",
)
def get_academic_publications(
    db: Annotated[Session, Depends(get_db)],
    subject_category: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedAcademicResponse:
    """List academic papers with explicit licence and secondary authority metadata."""
    items, total = list_academic_publications(
        db, subject_category=subject_category, page=page, page_size=page_size
    )
    return PaginatedAcademicResponse(
        items=[AcademicPublicationResponse.model_validate(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@books_admin_router.post(
    "/books",
    status_code=201,
    response_model=CreateBookResponse,
    summary="Register a legal book and initial edition as metadata_only (Admin/Reviewer only)",
)
def admin_create_book(
    payload: CreateBookRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> CreateBookResponse:
    """Register book bibliographic metadata before licence upload and chapter ingestion."""
    book, edition = create_book_with_edition(
        db,
        actor_id=actor.id,
        title=payload.title,
        authors=payload.authors,
        publisher=payload.publisher,
        isbn=payload.isbn,
        subject_category=payload.subject_category,
        language=payload.language,
        source_type=payload.source_type,
        description=payload.description,
        edition_label=payload.edition_label,
        publication_year=payload.publication_year,
        publication_date=payload.publication_date,
        last_verified_date=payload.last_verified_date,
        is_current_edition=payload.is_current_edition,
        request_id=_request_id(request),
    )
    reloaded = get_book_detail(db, book.id)
    target_ed = next(e for e in reloaded.editions if e.id == edition.id)
    return CreateBookResponse(
        book=_serialize_book(reloaded),
        edition=_serialize_edition(target_ed),
    )


@books_admin_router.post(
    "/books/editions/{edition_id}/licence",
    status_code=201,
    response_model=BookLicenceResponse,
    summary="Upload copyright permission/licence proof for a book edition",
)
async def admin_upload_edition_licence(
    edition_id: uuid.UUID,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    licence_type: LicenceType = Form(...),
    holder_name: str = Form(..., min_length=2, max_length=300),
    redistributable: bool = Form(False),
    approved_for_ingestion: bool = Form(True),
    valid_until: date | None = Form(None),
    permission_note: str | None = Form(None),
    proof_file: UploadFile | None = File(None),
) -> BookLicenceResponse:
    """Record copyright permission document before unlocking chapter ingestion."""
    proof_bytes: bytes | None = None
    proof_filename: str | None = None
    if proof_file is not None and proof_file.filename:
        proof_bytes = await proof_file.read()
        proof_filename = proof_file.filename

    lic = record_edition_licence(
        db,
        edition_id=edition_id,
        actor_id=actor.id,
        storage=storage,
        settings=settings,
        licence_type=licence_type,
        holder_name=holder_name,
        redistributable=redistributable,
        approved_for_ingestion=approved_for_ingestion,
        valid_until=valid_until,
        permission_note=permission_note,
        proof_filename=proof_filename,
        proof_bytes=proof_bytes,
        request_id=_request_id(request),
    )
    return BookLicenceResponse.model_validate(lic)


@books_admin_router.post(
    "/books/editions/{edition_id}/ingest",
    response_model=BookPublishResponse,
    summary="Extract chapters and pages for a licensed book edition (403 without licence)",
)
async def admin_ingest_book_edition(
    edition_id: uuid.UUID,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    ocr_engine: Annotated[OCREngine, Depends(get_ocr_engine)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
    raw_text: str | None = Form(None),
    publish_immediately: bool = Form(False),
    file: UploadFile | None = File(None),
) -> BookPublishResponse:
    """Ingest full book text & chapters only when approved copyright permission exists."""
    file_bytes: bytes | None = None
    filename: str | None = None
    if file is not None and file.filename:
        file_bytes = await file.read()
        filename = file.filename

    edition = ingest_edition_content(
        db,
        edition_id=edition_id,
        actor_id=actor.id,
        storage=storage,
        ocr_engine=ocr_engine,
        settings=settings,
        raw_text=raw_text,
        filename=filename,
        file_bytes=file_bytes,
        publish_immediately=publish_immediately,
        request_id=_request_id(request),
    )
    chunks_indexed = 0
    if publish_immediately and edition.document_id is not None:
        chunks_indexed = await reindex_document(
            db,
            document_id=edition.document_id,
            embedder=embedder,
            vector_store=vector_store,
            actor_id=actor.id,
            request_id=_request_id(request),
        )
    book = get_book_detail(db, edition.book_id)
    target_ed = next(e for e in book.editions if e.id == edition.id)
    return BookPublishResponse(
        edition=_serialize_edition(target_ed),
        chunks_indexed=chunks_indexed,
    )


@books_admin_router.post(
    "/books/editions/{edition_id}/publish",
    response_model=BookPublishResponse,
    summary="Approve & publish a licensed book edition and index chapters into RAG",
)
async def admin_publish_book_edition(
    edition_id: uuid.UUID,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
) -> BookPublishResponse:
    """Verify licence, publish edition, and index chapters into secondary RAG search."""
    edition = prepare_edition_for_publish(
        db,
        edition_id=edition_id,
        actor_id=actor.id,
        request_id=_request_id(request),
    )
    chunks_indexed = 0
    if edition.document_id is not None:
        chunks_indexed = await reindex_document(
            db,
            document_id=edition.document_id,
            embedder=embedder,
            vector_store=vector_store,
            actor_id=actor.id,
            request_id=_request_id(request),
        )
    book = get_book_detail(db, edition.book_id)
    target_ed = next(e for e in book.editions if e.id == edition.id)
    return BookPublishResponse(
        edition=_serialize_edition(target_ed),
        chunks_indexed=chunks_indexed,
    )


@books_admin_router.post(
    "/academic-publications",
    status_code=201,
    response_model=AcademicPublicationResponse,
    summary="Register (and optionally ingest/publish) a licensed academic paper",
)
async def admin_create_academic_publication(
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
    title: str = Form(..., min_length=2, max_length=500),
    authors_csv: str = Form(..., min_length=2),
    journal_or_venue: str = Form(..., min_length=2, max_length=300),
    publication_year: int = Form(..., ge=1800, le=2100),
    doi_or_identifier: str | None = Form(None),
    subject_category: BookSubject = Form(BookSubject.ACADEMIC_RESEARCH),
    licence_type: LicenceType = Form(...),
    approved_for_ingestion: bool = Form(False),
    raw_text: str | None = Form(None),
    publish_immediately: bool = Form(False),
    proof_file: UploadFile | None = File(None),
) -> AcademicPublicationResponse:
    """Register an academic paper with strict licence validation before indexing."""
    proof_bytes: bytes | None = None
    proof_filename: str | None = None
    if proof_file is not None and proof_file.filename:
        proof_bytes = await proof_file.read()
        proof_filename = proof_file.filename

    authors = [a.strip() for a in authors_csv.split(",") if a.strip()]
    pub = create_academic_publication(
        db,
        actor_id=actor.id,
        storage=storage,
        settings=settings,
        title=title,
        authors=authors,
        journal_or_venue=journal_or_venue,
        publication_year=publication_year,
        doi_or_identifier=doi_or_identifier,
        subject_category=subject_category,
        licence_type=licence_type,
        approved_for_ingestion=approved_for_ingestion,
        raw_text=raw_text,
        proof_filename=proof_filename,
        proof_bytes=proof_bytes,
        publish_immediately=publish_immediately,
        request_id=_request_id(request),
    )
    if (
        pub.status == BookStatus.PUBLISHED.value
        and pub.document_id is not None
        and pub.approved_for_ingestion
    ):
        await reindex_document(
            db,
            document_id=pub.document_id,
            embedder=embedder,
            vector_store=vector_store,
            actor_id=actor.id,
            request_id=_request_id(request),
        )
    return AcademicPublicationResponse.model_validate(pub)
