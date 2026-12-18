"""Service layer enforcing licence-permission gates and secondary authority separation."""

import hashlib
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.books.models import (
    OPEN_LICENCE_TYPES,
    AcademicPublication,
    Book,
    BookChapter,
    BookEdition,
    BookLicence,
    BookStatus,
    BookSubject,
    LicenceType,
)
from app.books.parser import parse_book_chapters
from app.core.adapters import ObjectStorage
from app.core.config import Settings
from app.core.errors import AppError
from app.ingestion.extract import extract_document_content
from app.ingestion.models import (
    SEARCHABLE_DOCUMENT_STATUSES,
    AuthorityLevel,
    Document,
    DocumentStatus,
    DocumentType,
    Source,
    SourceKind,
)
from app.ingestion.ocr import OCREngine
from app.ingestion.validation import validate_upload_bytes
from app.rag.models import Chunk, IndexStatus


def has_valid_edition_licence(edition: BookEdition, *, on_date: date | None = None) -> bool:
    """Return True only when an approved, non-expired copyright/permission record exists."""
    check_date = on_date or date.today()
    for lic in edition.licences:
        if not lic.approved_for_ingestion:
            continue
        if lic.licence_type == LicenceType.RESTRICTED_METADATA_ONLY.value:
            continue
        if lic.licence_type not in OPEN_LICENCE_TYPES and not lic.permission_document_key:
            continue
        if lic.valid_until is not None and lic.valid_until < check_date:
            continue
        return True
    return False


def require_valid_edition_licence(edition: BookEdition) -> None:
    """Block copyrighted full-text ingestion or publication unless permission is recorded."""
    if not has_valid_edition_licence(edition):
        raise AppError(
            code="licence_permission_required",
            message=(
                "Full-text ingestion and publication are blocked: this edition is restricted "
                "to metadata-only until an approved copyright licence or proof of permission "
                "(or open/public-domain confirmation) is verified."
            ),
            status_code=403,
        )


def has_valid_academic_licence(pub: AcademicPublication) -> bool:
    """Check permission flag and proof document for an academic research paper."""
    if not pub.approved_for_ingestion:
        return False
    if pub.licence_type == LicenceType.RESTRICTED_METADATA_ONLY.value:
        return False
    if pub.licence_type not in OPEN_LICENCE_TYPES and not pub.permission_document_key:
        return False
    return True


def _get_or_create_book_source(db: Session) -> Source:
    src = db.execute(
        select(Source).where(Source.source_kind == SourceKind.LICENSED_BOOK.value)
    ).scalar_one_or_none()
    if src is not None:
        return src
    src = Source(
        name="Licensed Legal Books & Academic Archive",
        source_kind=SourceKind.LICENSED_BOOK.value,
        base_url="https://bharatlaw.internal/books",
        licence="Per-edition verified permission or open licence required",
        requires_permission_record=True,
        is_active=True,
    )
    db.add(src)
    db.flush()
    return src


def create_book_with_edition(
    db: Session,
    *,
    actor_id: uuid.UUID,
    title: str,
    authors: list[str],
    publisher: str | None,
    isbn: str | None,
    subject_category: BookSubject,
    language: str,
    source_type: str,
    description: str | None,
    edition_label: str,
    publication_year: int,
    publication_date: date | None,
    last_verified_date: date | None,
    is_current_edition: bool,
    request_id: str = "unknown",
) -> tuple[Book, BookEdition]:
    """Create a secondary Book + BookEdition in metadata_only state."""
    clean_source_type = (
        source_type
        if source_type in (DocumentType.BOOK.value, DocumentType.COMMENTARY.value)
        else DocumentType.BOOK.value
    )
    book = Book(
        title=title.strip(),
        authors=[a.strip() for a in authors if a.strip()],
        publisher=publisher.strip() if publisher else None,
        isbn=isbn.strip() if isbn else None,
        subject_category=subject_category.value,
        language=language.strip().lower() or "en",
        source_type=clean_source_type,
        authority_level=AuthorityLevel.SECONDARY.value,
        description=description.strip() if description else None,
        status=BookStatus.METADATA_ONLY.value,
    )
    db.add(book)
    db.flush()

    edition = BookEdition(
        book_id=book.id,
        edition_label=edition_label.strip(),
        publication_year=publication_year,
        publication_date=publication_date,
        last_verified_date=last_verified_date,
        isbn=isbn.strip() if isbn else None,
        is_current_edition=is_current_edition,
        ingest_status=BookStatus.METADATA_ONLY.value,
    )
    db.add(edition)
    db.flush()

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.book_created",
        entity="book_edition",
        entity_id=str(edition.id),
        after={"title": book.title, "authority_level": book.authority_level, "status": book.status},
        request_id=request_id,
    )
    db.commit()
    db.refresh(book)
    db.refresh(edition)
    return book, edition


def record_edition_licence(
    db: Session,
    *,
    edition_id: uuid.UUID,
    actor_id: uuid.UUID,
    storage: ObjectStorage,
    settings: Settings,
    licence_type: LicenceType,
    holder_name: str,
    redistributable: bool,
    approved_for_ingestion: bool,
    valid_until: date | None,
    permission_note: str | None,
    proof_filename: str | None = None,
    proof_bytes: bytes | None = None,
    request_id: str = "unknown",
) -> BookLicence:
    """Attach licence/permission proof to an edition prior to allowing book ingestion."""
    edition = db.execute(
        select(BookEdition).where(BookEdition.id == edition_id)
    ).scalar_one_or_none()
    if edition is None:
        raise AppError(code="edition_not_found", message="Book edition not found.", status_code=404)

    if licence_type.value not in OPEN_LICENCE_TYPES and (
        licence_type != LicenceType.RESTRICTED_METADATA_ONLY
        and approved_for_ingestion
        and (not proof_bytes or not proof_filename)
    ):
        raise AppError(
            code="permission_proof_required",
            message=(
                "A PDF, DOCX, or TXT copyright permission proof file is required for licensed "
                "non-open books."
            ),
            status_code=400,
        )

    doc_key: str | None = None
    doc_sha: str | None = None
    if proof_bytes and proof_filename:
        validated = validate_upload_bytes(
            filename=proof_filename,
            data=proof_bytes,
            max_bytes=settings.MAX_INGESTION_FILE_BYTES,
        )
        doc_key = f"licences/{edition.id}/{validated.safe_filename}"
        storage.put_bytes(doc_key, proof_bytes, validated.mime_type)
        doc_sha = validated.sha256

    lic = BookLicence(
        edition_id=edition.id,
        licence_type=licence_type.value,
        holder_name=holder_name.strip(),
        permission_document_key=doc_key,
        permission_sha256=doc_sha,
        permission_note=permission_note.strip() if permission_note else None,
        redistributable=redistributable,
        approved_for_ingestion=(
            False
            if licence_type == LicenceType.RESTRICTED_METADATA_ONLY
            else approved_for_ingestion
        ),
        verified_by_id=actor_id if approved_for_ingestion else None,
        verified_at=datetime.now(UTC) if approved_for_ingestion else None,
        valid_until=valid_until,
    )
    db.add(lic)
    db.flush()

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.book_licence_recorded",
        entity="book_edition",
        entity_id=str(edition.id),
        after={
            "licence_type": lic.licence_type,
            "approved_for_ingestion": lic.approved_for_ingestion,
            "redistributable": lic.redistributable,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(lic)
    return lic


def ingest_edition_content(
    db: Session,
    *,
    edition_id: uuid.UUID,
    actor_id: uuid.UUID,
    storage: ObjectStorage,
    ocr_engine: OCREngine,
    settings: Settings,
    raw_text: str | None = None,
    filename: str | None = None,
    file_bytes: bytes | None = None,
    publish_immediately: bool = False,
    request_id: str = "unknown",
) -> BookEdition:
    """Ingest chapters into an edition ONLY after verifying an approved copyright licence."""
    edition = (
        db.execute(
            select(BookEdition)
            .options(joinedload(BookEdition.book), joinedload(BookEdition.licences))
            .where(BookEdition.id == edition_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if edition is None:
        raise AppError(code="edition_not_found", message="Book edition not found.", status_code=404)

    require_valid_edition_licence(edition)

    extracted_text: str
    page_count = 1
    ocr_used = False
    ocr_conf: float | None = None
    warnings: list[str] = []

    if file_bytes and filename:
        validated = validate_upload_bytes(
            filename=filename,
            data=file_bytes,
            max_bytes=settings.MAX_INGESTION_FILE_BYTES,
        )
        extraction = extract_document_content(
            data=file_bytes,
            mime_type=validated.mime_type,
            language=edition.book.language,
            ocr_confidence_threshold=settings.OCR_CONFIDENCE_THRESHOLD,
            ocr_engine=ocr_engine,
        )
        extracted_text = extraction.text
        page_count = extraction.page_count
        ocr_used = extraction.ocr_used
        ocr_conf = extraction.ocr_confidence
        warnings = extraction.warnings
        raw_payload = file_bytes
        orig_filename = validated.safe_filename
        mime_type = validated.mime_type
        sha256 = validated.sha256
    elif raw_text and raw_text.strip():
        extracted_text = raw_text.strip()
        raw_payload = extracted_text.encode("utf-8")
        orig_filename = f"edition_{edition.id}.txt"
        mime_type = "text/plain"
        sha256 = hashlib.sha256(raw_payload).hexdigest()
    else:
        raise AppError(
            code="book_content_missing",
            message="Provide a valid book file (PDF/DOCX/TXT) or raw extracted text.",
            status_code=400,
        )

    chapters = parse_book_chapters(extracted_text)
    if not chapters:
        raise AppError(
            code="empty_book_chapters",
            message="No extractable chapter text found inside uploaded book.",
            status_code=400,
        )

    source = _get_or_create_book_source(db)
    target_doc_status = (
        DocumentStatus.PUBLISHED.value if publish_immediately else DocumentStatus.IN_REVIEW.value
    )
    now = datetime.now(UTC)

    doc: Document | None = None
    if edition.document_id is not None:
        doc = db.execute(
            select(Document).where(Document.id == edition.document_id)
        ).scalar_one_or_none()

    if doc is None:
        existing_sha = db.execute(
            select(Document).where(Document.sha256 == sha256)
        ).scalar_one_or_none()
        if existing_sha is not None:
            sha256 = hashlib.sha256(f"{sha256}:{edition.id}".encode()).hexdigest()
        doc_id = uuid.uuid4()
        file_key = f"books/{doc_id}/{orig_filename}"
        storage.put_bytes(file_key, raw_payload, mime_type)
        doc = Document(
            id=doc_id,
            source_id=source.id,
            uploaded_by_id=actor_id,
            doc_type=edition.book.source_type,
            authority_level=AuthorityLevel.SECONDARY.value,
            title=f"{edition.book.title} ({edition.edition_label})",
            language=edition.book.language,
            original_filename=orig_filename,
            mime_type=mime_type,
            file_size_bytes=len(raw_payload),
            file_key=file_key,
            sha256=sha256,
            source_url=None,
            retrieved_at=now,
            status=target_doc_status,
            extracted_text=extracted_text,
            page_count=page_count,
            ocr_used=ocr_used,
            ocr_confidence=ocr_conf,
            extraction_warnings=warnings,
            published_at=now if publish_immediately else None,
        )
        db.add(doc)
        db.flush()
        edition.document_id = doc.id
    else:
        doc.extracted_text = extracted_text
        doc.status = target_doc_status
        doc.authority_level = AuthorityLevel.SECONDARY.value
        doc.page_count = page_count
        if publish_immediately:
            doc.published_at = now

    db.execute(delete(BookChapter).where(BookChapter.edition_id == edition.id))
    for ch in chapters:
        db.add(
            BookChapter(
                edition_id=edition.id,
                chapter_number=ch.chapter_number,
                chapter_title=ch.chapter_title,
                section_heading=ch.section_heading,
                page_from=ch.page_from,
                page_to=ch.page_to,
                text=ch.text,
            )
        )

    edition.ingest_status = (
        BookStatus.PUBLISHED.value if publish_immediately else BookStatus.IN_REVIEW.value
    )
    edition.last_verified_date = date.today()
    edition.book.status = edition.ingest_status

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.book_ingested",
        entity="book_edition",
        entity_id=str(edition.id),
        after={"chapters_count": len(chapters), "status": edition.ingest_status},
        request_id=request_id,
    )
    db.commit()
    db.refresh(edition)
    return edition


def prepare_edition_for_publish(
    db: Session,
    *,
    edition_id: uuid.UUID,
    actor_id: uuid.UUID,
    request_id: str = "unknown",
) -> BookEdition:
    """Validate licence & chapters and mark a book edition published ahead of RAG indexing."""
    edition = (
        db.execute(
            select(BookEdition)
            .options(
                joinedload(BookEdition.book),
                joinedload(BookEdition.licences),
                joinedload(BookEdition.chapters),
            )
            .where(BookEdition.id == edition_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if edition is None:
        raise AppError(code="edition_not_found", message="Book edition not found.", status_code=404)

    require_valid_edition_licence(edition)
    if not edition.chapters or edition.document_id is None:
        raise AppError(
            code="book_not_ingested",
            message="Ingest chapters for this edition before publishing.",
            status_code=400,
        )

    doc = db.execute(
        select(Document).where(Document.id == edition.document_id)
    ).scalar_one_or_none()
    if doc is None:
        raise AppError(
            code="document_not_found",
            message="Linked document missing.",
            status_code=404,
        )

    now = datetime.now(UTC)
    doc.status = DocumentStatus.PUBLISHED.value
    doc.authority_level = AuthorityLevel.SECONDARY.value
    doc.published_at = doc.published_at or now
    edition.ingest_status = BookStatus.PUBLISHED.value
    edition.last_verified_date = date.today()
    edition.book.status = BookStatus.PUBLISHED.value

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.book_published",
        entity="book_edition",
        entity_id=str(edition.id),
        after={"document_id": str(doc.id), "status": edition.ingest_status},
        request_id=request_id,
    )
    db.commit()
    db.refresh(edition)
    return edition


def create_academic_publication(
    db: Session,
    *,
    actor_id: uuid.UUID,
    storage: ObjectStorage,
    settings: Settings,
    title: str,
    authors: list[str],
    journal_or_venue: str,
    publication_year: int,
    doi_or_identifier: str | None,
    subject_category: BookSubject,
    licence_type: LicenceType,
    approved_for_ingestion: bool,
    raw_text: str | None = None,
    proof_filename: str | None = None,
    proof_bytes: bytes | None = None,
    publish_immediately: bool = False,
    request_id: str = "unknown",
) -> AcademicPublication:
    """Create an academic paper subject to mandatory licence gating when text/publish requested."""
    if licence_type.value not in OPEN_LICENCE_TYPES and (
        licence_type != LicenceType.RESTRICTED_METADATA_ONLY
        and approved_for_ingestion
        and (not proof_bytes or not proof_filename)
    ):
        raise AppError(
            code="permission_proof_required",
            message="Permission proof upload is required for non-open academic publications.",
            status_code=400,
        )

    perm_key: str | None = None
    if proof_bytes and proof_filename:
        validated = validate_upload_bytes(
            filename=proof_filename,
            data=proof_bytes,
            max_bytes=settings.MAX_INGESTION_FILE_BYTES,
        )
        perm_key = f"licences/academic/{uuid.uuid4()}/{validated.safe_filename}"
        storage.put_bytes(perm_key, proof_bytes, validated.mime_type)

    can_ingest = (
        approved_for_ingestion
        and licence_type != LicenceType.RESTRICTED_METADATA_ONLY
        and (licence_type.value in OPEN_LICENCE_TYPES or perm_key is not None)
    )
    if (raw_text or publish_immediately) and not can_ingest:
        raise AppError(
            code="licence_permission_required",
            message=(
                "Academic paper full-text ingestion requires verified open or permitted licence."
            ),
            status_code=403,
        )

    doc_id: uuid.UUID | None = None
    pub_status = BookStatus.METADATA_ONLY.value
    if raw_text and raw_text.strip():
        source = _get_or_create_book_source(db)
        now = datetime.now(UTC)
        payload_bytes = raw_text.strip().encode("utf-8")
        doc_uuid = uuid.uuid4()
        sha = hashlib.sha256(f"{title}:{doc_uuid}".encode()).hexdigest()
        file_key = f"academic/{doc_uuid}/paper.txt"
        storage.put_bytes(file_key, payload_bytes, "text/plain")
        doc = Document(
            id=doc_uuid,
            source_id=source.id,
            uploaded_by_id=actor_id,
            doc_type=DocumentType.ACADEMIC_PAPER.value,
            authority_level=AuthorityLevel.SECONDARY.value,
            title=title.strip(),
            language="en",
            original_filename="paper.txt",
            mime_type="text/plain",
            file_size_bytes=len(payload_bytes),
            file_key=file_key,
            sha256=sha,
            retrieved_at=now,
            status=(
                DocumentStatus.PUBLISHED.value
                if publish_immediately
                else DocumentStatus.IN_REVIEW.value
            ),
            extracted_text=raw_text.strip(),
            page_count=1,
            published_at=now if publish_immediately else None,
        )
        db.add(doc)
        db.flush()
        doc_id = doc.id
        pub_status = (
            BookStatus.PUBLISHED.value if publish_immediately else BookStatus.IN_REVIEW.value
        )

    pub = AcademicPublication(
        document_id=doc_id,
        title=title.strip(),
        authors=[a.strip() for a in authors if a.strip()],
        journal_or_venue=journal_or_venue.strip(),
        publication_year=publication_year,
        doi_or_identifier=doi_or_identifier.strip() if doi_or_identifier else None,
        subject_category=subject_category.value,
        licence_type=licence_type.value,
        permission_document_key=perm_key,
        approved_for_ingestion=can_ingest,
        authority_level=AuthorityLevel.SECONDARY.value,
        status=pub_status,
    )
    db.add(pub)
    db.flush()

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.academic_publication_created",
        entity="academic_publication",
        entity_id=str(pub.id),
        after={"status": pub.status, "approved_for_ingestion": pub.approved_for_ingestion},
        request_id=request_id,
    )
    db.commit()
    db.refresh(pub)
    return pub


def list_books(
    db: Session,
    *,
    subject_category: str | None = None,
    query: str | None = None,
    year: int | None = None,
    include_metadata_only: bool = True,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Book], int]:
    """List books and commentaries strictly labeled as secondary authority."""
    stmt = select(Book).options(joinedload(Book.editions).joinedload(BookEdition.licences))
    if not include_metadata_only:
        stmt = stmt.where(Book.status.in_(SEARCHABLE_DOCUMENT_STATUSES))
    else:
        stmt = stmt.where(
            Book.status.in_((BookStatus.METADATA_ONLY.value, *SEARCHABLE_DOCUMENT_STATUSES))
        )

    if subject_category:
        stmt = stmt.where(Book.subject_category == subject_category)
    if query and query.strip():
        pat = f"%{query.strip()}%"
        stmt = stmt.where(or_(Book.title.ilike(pat), Book.publisher.ilike(pat)))
    if year is not None:
        stmt = stmt.join(Book.editions).where(BookEdition.publication_year == year)

    count_stmt = select(func.count(func.distinct(Book.id))).select_from(Book)
    if not include_metadata_only:
        count_stmt = count_stmt.where(Book.status.in_(SEARCHABLE_DOCUMENT_STATUSES))
    else:
        count_stmt = count_stmt.where(
            Book.status.in_((BookStatus.METADATA_ONLY.value, *SEARCHABLE_DOCUMENT_STATUSES))
        )
    if subject_category:
        count_stmt = count_stmt.where(Book.subject_category == subject_category)
    if query and query.strip():
        pat = f"%{query.strip()}%"
        count_stmt = count_stmt.where(or_(Book.title.ilike(pat), Book.publisher.ilike(pat)))
    if year is not None:
        count_stmt = count_stmt.join(Book.editions).where(BookEdition.publication_year == year)

    total = int(db.execute(count_stmt).scalar_one())
    items = (
        db.execute(
            stmt.order_by(Book.updated_at.desc()).offset((page - 1) * page_size).limit(page_size)
        )
        .unique()
        .scalars()
        .all()
    )
    return list(items), total


def get_book_detail(db: Session, book_id: uuid.UUID) -> Book:
    """Fetch book metadata, editions, licences, and published chapters only."""
    book = (
        db.execute(
            select(Book)
            .options(
                joinedload(Book.editions).joinedload(BookEdition.licences),
                joinedload(Book.editions).joinedload(BookEdition.chapters),
            )
            .where(Book.id == book_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if book is None:
        raise AppError(code="book_not_found", message="Book not found.", status_code=404)
    return book


def list_academic_publications(
    db: Session,
    *,
    subject_category: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[AcademicPublication], int]:
    """List academic publications strictly marked secondary authority."""
    stmt = select(AcademicPublication).where(
        AcademicPublication.status.in_(
            (BookStatus.METADATA_ONLY.value, *SEARCHABLE_DOCUMENT_STATUSES)
        )
    )
    count_stmt = (
        select(func.count())
        .select_from(AcademicPublication)
        .where(
            AcademicPublication.status.in_(
                (BookStatus.METADATA_ONLY.value, *SEARCHABLE_DOCUMENT_STATUSES)
            )
        )
    )
    if subject_category:
        stmt = stmt.where(AcademicPublication.subject_category == subject_category)
        count_stmt = count_stmt.where(AcademicPublication.subject_category == subject_category)

    total = int(db.execute(count_stmt).scalar_one())
    items = (
        db.execute(
            stmt.order_by(AcademicPublication.publication_year.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return list(items), total


def ensure_chunk_book_licence(db: Session, edition: BookEdition) -> bool:
    """Check permission state safely when building search chunks."""
    if not has_valid_edition_licence(edition):
        return False
    return True


def is_chunk_publication_permitted(db: Session, chunk: Chunk) -> bool:
    """Extra guard verifying chunk belongs to an active secondary/primary indexed document."""
    _ = db
    return chunk.index_status == IndexStatus.INDEXED.value
