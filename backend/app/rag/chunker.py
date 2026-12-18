"""Legal-structure chunker for Constitution, Legislation, Judgments, and Documents."""

import re
import uuid
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.books.models import AcademicPublication, BookEdition
from app.books.service import has_valid_academic_licence, has_valid_edition_licence
from app.ingestion.models import AuthorityLevel, Document
from app.judgments.models import Court, Judgment, JudgmentParagraph
from app.legal.models import Act, Provision, ProvisionKind

_PAGE_HEADER_RE = re.compile(r"^\[Page\s+(\d+)(?:\s+·\s+OCR)?\]$", re.IGNORECASE)
_SUBSECTION_SPLIT_RE = re.compile(r"(?m)(?=^\(\d+[A-Za-z]?\)\s+)")


@dataclass(frozen=True)
class DraftChunk:
    """Unsaved chunk ready for embedding and persistence."""

    ordinal: int
    source_type: str
    authority_level: str
    heading_path: str
    text: str
    token_count: int
    provision_version_id: uuid.UUID | None = None
    judgment_id: uuid.UUID | None = None
    court_level: str | None = None
    state: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    decision_date: date | None = None
    provision_number: str | None = None
    page_from: int | None = None
    page_to: int | None = None
    para_from: int | None = None
    para_to: int | None = None


def estimate_tokens(text: str) -> int:
    """Estimate token count conservatively from whitespace/punctuation segments."""
    return max(1, int(len(text.split()) * 1.25)) if text.strip() else 0


def _split_long_provision(heading: str, body: str, max_tokens: int = 700) -> list[str]:
    """Split oversized statutory sections at sub-section boundaries repeating the heading."""
    if estimate_tokens(body) <= max_tokens:
        return [f"{heading}\n{body}".strip()]

    parts = [p.strip() for p in _SUBSECTION_SPLIT_RE.split(body) if p.strip()]
    if len(parts) <= 1:
        parts = [p.strip() for p in body.split("\n\n") if p.strip()]
    if len(parts) <= 1:
        words = body.split()
        step = max(120, int(max_tokens / 1.25))
        parts = [" ".join(words[i : i + step]) for i in range(0, len(words), step)]

    chunks: list[str] = []
    current: list[str] = []
    current_tokens = 0
    for part in parts:
        ptok = estimate_tokens(part)
        if current and current_tokens + ptok > max_tokens:
            chunks.append(f"{heading}\n" + "\n".join(current))
            current = [part]
            current_tokens = ptok
        else:
            current.append(part)
            current_tokens += ptok
    if current:
        chunks.append(f"{heading}\n" + "\n".join(current))
    return chunks


def build_chunks_for_document(db: Session, document: Document) -> list[DraftChunk]:
    """Generate structure-aware chunks for an approved/published document."""
    # 1. Structured Act or Constitution linked to this Document
    act = db.execute(select(Act).where(Act.document_id == document.id)).scalar_one_or_none()
    if act is not None:
        return _chunk_structured_act(db, document, act)

    # 2. Structured Judgment linked to this Document
    judgment = (
        db.execute(
            select(Judgment)
            .options(joinedload(Judgment.paragraphs))
            .where(Judgment.document_id == document.id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if judgment is not None:
        court = db.execute(select(Court).where(Court.id == judgment.court_id)).scalar_one_or_none()
        return _chunk_structured_judgment(document, judgment, court)

    # 3. Structured Licensed Book Edition linked to this Document
    edition = (
        db.execute(
            select(BookEdition)
            .options(
                joinedload(BookEdition.book),
                joinedload(BookEdition.licences),
                joinedload(BookEdition.chapters),
            )
            .where(BookEdition.document_id == document.id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if edition is not None:
        return _chunk_structured_book_edition(document, edition)

    # 4. Licensed Academic Publication linked to this Document
    acad = db.execute(
        select(AcademicPublication).where(AcademicPublication.document_id == document.id)
    ).scalar_one_or_none()
    if acad is not None:
        return _chunk_academic_publication(document, acad)

    # 5. Generic page/paragraph-aware fallback for raw approved texts/books
    return _chunk_generic_document(document)


def _chunk_structured_book_edition(document: Document, edition: BookEdition) -> list[DraftChunk]:
    """Chunk approved book chapters strictly as secondary authority with page metadata."""
    if not has_valid_edition_licence(edition):
        return []
    ordered_chapters = sorted(edition.chapters, key=lambda c: c.chapter_number)
    if not ordered_chapters:
        return []

    book = edition.book
    chunks: list[DraftChunk] = []
    ordinal = 0
    for ch in ordered_chapters:
        heading_path = (
            f"{book.title} ({edition.edition_label}, {edition.publication_year}) > "
            f"Ch. {ch.chapter_number}: {ch.chapter_title}"
        )
        heading_line = f"Chapter {ch.chapter_number}: {ch.chapter_title}"
        if ch.section_heading:
            heading_line = f"{heading_line} — {ch.section_heading}"
        for piece in _split_long_provision(heading_line, ch.text, max_tokens=600):
            ordinal += 1
            chunks.append(
                DraftChunk(
                    ordinal=ordinal,
                    source_type=document.doc_type,
                    authority_level=AuthorityLevel.SECONDARY.value,
                    heading_path=heading_path[:500],
                    text=piece,
                    token_count=estimate_tokens(piece),
                    page_from=ch.page_from,
                    page_to=ch.page_to,
                )
            )
    return chunks


def _chunk_academic_publication(document: Document, pub: AcademicPublication) -> list[DraftChunk]:
    """Chunk licensed academic papers strictly as secondary authority."""
    if not has_valid_academic_licence(pub):
        return []
    base = _chunk_generic_document(document)
    return [
        DraftChunk(
            ordinal=c.ordinal,
            source_type=document.doc_type,
            authority_level=AuthorityLevel.SECONDARY.value,
            heading_path=f"{pub.title} ({pub.journal_or_venue}, {pub.publication_year})"[:500],
            text=c.text,
            token_count=c.token_count,
            page_from=c.page_from,
            page_to=c.page_to,
        )
        for c in base
    ]


def _chunk_structured_act(db: Session, document: Document, act: Act) -> list[DraftChunk]:
    provisions = (
        db.execute(
            select(Provision)
            .options(joinedload(Provision.versions))
            .where(Provision.act_id == act.id)
            .order_by(Provision.sort_order.asc())
        )
        .unique()
        .scalars()
        .all()
    )
    prov_by_id = {p.id: p for p in provisions}
    chunks: list[DraftChunk] = []
    ordinal = 0

    for prov in provisions:
        if prov.kind in (ProvisionKind.PART.value, ProvisionKind.CHAPTER.value):
            continue
        parent_label = ""
        if prov.parent_id and prov.parent_id in prov_by_id:
            parent = prov_by_id[prov.parent_id]
            parent_label = f" > {parent.kind.title()} {parent.number}"
        heading_path = f"{act.short_title}{parent_label} > {prov.kind.title()} {prov.number}"
        heading_line = f"{prov.kind.title()} {prov.number}: {prov.heading}"

        ordered_versions = sorted(prov.versions, key=lambda v: v.version_number)
        for ver in ordered_versions:
            for text_piece in _split_long_provision(heading_line, ver.text):
                ordinal += 1
                chunks.append(
                    DraftChunk(
                        ordinal=ordinal,
                        source_type=document.doc_type,
                        authority_level=document.authority_level,
                        heading_path=heading_path[:500],
                        text=text_piece,
                        token_count=estimate_tokens(text_piece),
                        provision_version_id=ver.id,
                        state=act.state,
                        effective_from=ver.effective_from,
                        effective_to=ver.effective_to,
                        provision_number=prov.number,
                    )
                )
    if chunks:
        return chunks
    return _chunk_generic_document(document)


def _chunk_structured_judgment(
    document: Document,
    judgment: Judgment,
    court: Court | None,
    target_min_tokens: int = 500,
    target_max_tokens: int = 800,
) -> list[DraftChunk]:
    ordered_paras: list[JudgmentParagraph] = sorted(
        judgment.paragraphs, key=lambda p: p.para_number
    )
    if not ordered_paras:
        return _chunk_generic_document(document)

    cit = judgment.neutral_citation or judgment.reported_citation or judgment.case_number
    base_heading = f"{judgment.case_title} ({cit})"

    chunks: list[DraftChunk] = []
    ordinal = 0
    buf: list[JudgmentParagraph] = []
    buf_tokens = 0

    def flush_group() -> None:
        nonlocal ordinal, buf, buf_tokens
        if not buf:
            return
        ordinal += 1
        para_from = buf[0].para_number
        para_to = buf[-1].para_number
        pages = [p.page_number for p in buf if p.page_number is not None]
        page_from = min(pages) if pages else None
        page_to = max(pages) if pages else None
        body = "\n".join(f"[Para {p.para_number}] {p.text}" for p in buf)
        chunks.append(
            DraftChunk(
                ordinal=ordinal,
                source_type=document.doc_type,
                authority_level=document.authority_level,
                heading_path=f"{base_heading} · Paras {para_from}-{para_to}"[:500],
                text=body,
                token_count=estimate_tokens(body),
                judgment_id=judgment.id,
                court_level=court.level if court else None,
                state=court.state if court else None,
                decision_date=judgment.decision_date,
                page_from=page_from,
                page_to=page_to,
                para_from=para_from,
                para_to=para_to,
            )
        )
        buf = []
        buf_tokens = 0

    for para in ordered_paras:
        ptok = estimate_tokens(para.text)
        if buf and buf_tokens >= target_min_tokens and (buf_tokens + ptok > target_max_tokens):
            flush_group()
        buf.append(para)
        buf_tokens += ptok
        if buf_tokens >= target_max_tokens:
            flush_group()

    flush_group()
    return chunks


def _chunk_generic_document(document: Document, max_tokens: int = 550) -> list[DraftChunk]:
    raw_text = (document.extracted_text or "").strip()
    if not raw_text:
        return []

    current_page = 1
    blocks: list[tuple[int, str]] = []
    para_buf: list[str] = []

    for line in raw_text.splitlines():
        stripped = line.strip()
        page_match = _PAGE_HEADER_RE.match(stripped)
        if page_match:
            if para_buf:
                blocks.append((current_page, " ".join(para_buf)))
                para_buf = []
            current_page = int(page_match.group(1))
            continue
        if not stripped:
            if para_buf:
                blocks.append((current_page, " ".join(para_buf)))
                para_buf = []
            continue
        para_buf.append(stripped)
    if para_buf:
        blocks.append((current_page, " ".join(para_buf)))

    chunks: list[DraftChunk] = []
    ordinal = 0
    group_texts: list[str] = []
    group_pages: list[int] = []
    group_tokens = 0

    def flush() -> None:
        nonlocal ordinal, group_texts, group_pages, group_tokens
        if not group_texts:
            return
        ordinal += 1
        p_from = min(group_pages)
        p_to = max(group_pages)
        body = "\n\n".join(group_texts)
        chunks.append(
            DraftChunk(
                ordinal=ordinal,
                source_type=document.doc_type,
                authority_level=document.authority_level,
                heading_path=f"{document.title} (pp. {p_from}-{p_to})"[:500],
                text=body,
                token_count=estimate_tokens(body),
                page_from=p_from,
                page_to=p_to,
            )
        )
        group_texts = []
        group_pages = []
        group_tokens = 0

    for page_num, txt in blocks:
        btok = estimate_tokens(txt)
        if group_texts and group_tokens + btok > max_tokens:
            flush()
        group_texts.append(txt)
        group_pages.append(page_num)
        group_tokens += btok
    flush()
    return chunks
