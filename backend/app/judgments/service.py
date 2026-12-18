"""Judgment search, metadata registration, verified precedent treatments, and similarity."""

import re
import uuid
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.auth.audit import record_audit_log
from app.core.errors import AppError
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.judgments.models import (
    Court,
    CourtLevel,
    Judgment,
    JudgmentParagraph,
    JudgmentRecordType,
    LegalCitation,
    PrecedentTreatment,
    TreatmentRelation,
)
from app.judgments.parser import extract_judgment_paragraphs, extract_judgment_references

_QUOTED_PHRASE_RE = re.compile(r'"([^"]+)"')


def _is_judgment_public(judgment: Judgment, doc: Document) -> bool:
    return doc.status in SEARCHABLE_DOCUMENT_STATUSES and judgment.verification_status in (
        "approved",
        "published",
    )


def create_court_record(
    db: Session,
    *,
    actor_id: uuid.UUID,
    name: str,
    short_code: str,
    level: CourtLevel,
    state: str | None,
    official_url: str | None,
    binding_scope: str,
    request_id: str = "unknown",
) -> Court:
    """Register an Indian court or tribunal."""
    existing = db.execute(
        select(Court).where(
            (Court.name == name.strip()) | (Court.short_code == short_code.strip().upper())
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="court_exists",
            message="A court with this name or short code already exists.",
            status_code=409,
        )

    court = Court(
        name=name.strip(),
        short_code=short_code.strip().upper(),
        level=level.value,
        state=state.strip() if state else None,
        official_url=official_url.strip() if official_url else None,
        binding_scope=binding_scope.strip(),
    )
    db.add(court)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.court_created",
        entity="court",
        entity_id=str(court.id),
        after={"name": court.name, "level": court.level},
        request_id=request_id,
    )
    db.commit()
    db.refresh(court)
    return court


def register_judgment_for_document(
    db: Session,
    *,
    actor_id: uuid.UUID,
    document_id: uuid.UUID,
    court_id: uuid.UUID,
    record_type: JudgmentRecordType,
    case_title: str,
    case_number: str,
    neutral_citation: str | None,
    reported_citation: str | None,
    bench: str | None,
    judges: list[str] | None,
    decision_date: date | None,
    disposal: str | None,
    attribution: str | None,
    request_id: str = "unknown",
) -> Judgment:
    """Create structured Judgment metadata and paragraph anchors from a Document."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    court = db.execute(select(Court).where(Court.id == court_id)).scalar_one_or_none()
    if court is None:
        raise AppError(code="court_not_found", message="Court not found.", status_code=404)

    existing = db.execute(
        select(Judgment).where(Judgment.document_id == document_id)
    ).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="judgment_already_registered",
            message="A judgment record already exists for this document.",
            status_code=409,
        )

    text = doc.extracted_text or ""
    refs = extract_judgment_references(text)
    is_pub = doc.status in SEARCHABLE_DOCUMENT_STATUSES

    judgment = Judgment(
        document_id=doc.id,
        court_id=court.id,
        record_type=record_type.value,
        case_title=case_title.strip(),
        case_number=case_number.strip(),
        neutral_citation=neutral_citation.strip() if neutral_citation else None,
        reported_citation=reported_citation.strip() if reported_citation else None,
        bench=bench.strip() if bench else None,
        judges=judges or [],
        decision_date=decision_date,
        disposal=disposal.strip() if disposal else None,
        acts_referenced=refs.acts,
        sections_referenced=refs.sections,
        articles_referenced=refs.articles,
        attribution=attribution.strip() if attribution else None,
        verification_status="published" if is_pub else "in_review",
        ai_summary=None,
    )
    db.add(judgment)
    db.flush()

    for para in extract_judgment_paragraphs(text):
        db.add(
            JudgmentParagraph(
                judgment_id=judgment.id,
                para_number=para.para_number,
                page_number=para.page_number,
                text=para.text,
            )
        )
    for cited_label in refs.citations:
        db.add(LegalCitation(from_document_id=doc.id, cited_label=cited_label))

    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.judgment_registered",
        entity="judgment",
        entity_id=str(judgment.id),
        after={
            "case_title": judgment.case_title,
            "verification_status": judgment.verification_status,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(judgment)
    return judgment


def add_verified_treatment(
    db: Session,
    *,
    actor_id: uuid.UUID,
    judgment_id: uuid.UUID,
    earlier_judgment_id: uuid.UUID,
    relation: TreatmentRelation,
    evidence_para: int,
    evidence_quote: str | None,
    request_id: str = "unknown",
) -> PrecedentTreatment:
    """Record a human-verified precedent treatment relationship with supporting paragraph."""
    if judgment_id == earlier_judgment_id:
        raise AppError(
            code="self_treatment_forbidden",
            message="A judgment cannot record precedent treatment against itself.",
            status_code=400,
        )

    later = db.execute(select(Judgment).where(Judgment.id == judgment_id)).scalar_one_or_none()
    earlier = db.execute(
        select(Judgment).where(Judgment.id == earlier_judgment_id)
    ).scalar_one_or_none()
    if later is None or earlier is None:
        raise AppError(code="judgment_not_found", message="Judgment not found.", status_code=404)

    treatment = PrecedentTreatment(
        judgment_id=later.id,
        earlier_judgment_id=earlier.id,
        relation=relation.value,
        evidence_para=evidence_para,
        evidence_quote=evidence_quote.strip() if evidence_quote else None,
        verified_by_id=actor_id,
        verified_at=datetime.now(UTC),
    )
    db.add(treatment)
    db.flush()
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.precedent_treatment_verified",
        entity="treatment",
        entity_id=str(treatment.id),
        after={
            "judgment_id": str(later.id),
            "earlier_judgment_id": str(earlier.id),
            "relation": treatment.relation,
            "evidence_para": evidence_para,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(treatment)
    return treatment


def _matches_query_expression(haystack: str, query: str) -> bool:
    """Evaluate exact quoted phrases and Boolean AND/OR terms over normalized text."""
    lowered = haystack.lower()
    quoted = [m.lower() for m in _QUOTED_PHRASE_RE.findall(query)]
    for phrase in quoted:
        if phrase not in lowered:
            return False

    remaining = _QUOTED_PHRASE_RE.sub(" ", query).strip()
    if not remaining:
        return True

    or_branches = [branch.strip() for branch in re.split(r"\bOR\b", remaining) if branch.strip()]
    for branch in or_branches:
        terms = [
            tok.strip().lower()
            for tok in re.split(r"\s+|\bAND\b", branch)
            if tok.strip() and tok.upper() != "AND"
        ]
        if all(term in lowered for term in terms):
            return True
    return False


def _extract_snippet(
    paragraphs: list[JudgmentParagraph], query: str | None
) -> tuple[str, int | None]:
    if not paragraphs:
        return "", None
    ordered = sorted(paragraphs, key=lambda p: p.para_number)
    if query and query.strip():
        for para in ordered:
            if _matches_query_expression(para.text, query):
                return para.text[:320], para.para_number
    return ordered[0].text[:320], ordered[0].para_number


def search_published_judgments(
    db: Session,
    *,
    q: str | None = None,
    court_id: uuid.UUID | None = None,
    court_level: CourtLevel | None = None,
    state: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    judge: str | None = None,
    case_number: str | None = None,
    citation: str | None = None,
    act: str | None = None,
    section: str | None = None,
    article: str | None = None,
    disposal: str | None = None,
    record_type: JudgmentRecordType | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[Judgment, Court, str, int | None]], int]:
    """Filter published judgments across metadata, citations, and exact/Boolean text."""
    stmt = (
        select(Judgment, Document, Court)
        .join(Document, Document.id == Judgment.document_id)
        .join(Court, Court.id == Judgment.court_id)
        .options(joinedload(Judgment.paragraphs))
        .where(
            Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
            Judgment.verification_status.in_(("approved", "published")),
        )
    )
    if court_id is not None:
        stmt = stmt.where(Judgment.court_id == court_id)
    if court_level is not None:
        stmt = stmt.where(Court.level == court_level.value)
    if state and state.strip():
        stmt = stmt.where(Court.state.ilike(f"%{state.strip()}%"))
    if date_from is not None:
        stmt = stmt.where(Judgment.decision_date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Judgment.decision_date <= date_to)
    if case_number and case_number.strip():
        stmt = stmt.where(Judgment.case_number.ilike(f"%{case_number.strip()}%"))
    if citation and citation.strip():
        cit = f"%{citation.strip()}%"
        stmt = stmt.where(
            Judgment.neutral_citation.ilike(cit) | Judgment.reported_citation.ilike(cit)
        )
    if disposal and disposal.strip():
        stmt = stmt.where(Judgment.disposal.ilike(f"%{disposal.strip()}%"))
    if record_type is not None:
        stmt = stmt.where(Judgment.record_type == record_type.value)

    rows = db.execute(stmt.order_by(Judgment.decision_date.desc())).unique().all()

    matched: list[tuple[Judgment, Court, str, int | None]] = []
    for judgment, doc, court in rows:
        if judge and judge.strip():
            j_needle = judge.strip().lower()
            if not any(j_needle in j.lower() for j in (judgment.judges or [])):
                continue
        if act and act.strip():
            a_needle = act.strip().lower()
            if not any(a_needle in a.lower() for a in (judgment.acts_referenced or [])):
                continue
        if section and section.strip():
            s_needle = section.strip().lower()
            if not any(s_needle in s.lower() for s in (judgment.sections_referenced or [])):
                continue
        if article and article.strip():
            art_needle = article.strip().lower()
            if not any(art_needle in a.lower() for a in (judgment.articles_referenced or [])):
                continue

        if q and q.strip():
            haystack = " ".join(
                [
                    judgment.case_title,
                    judgment.case_number,
                    judgment.neutral_citation or "",
                    judgment.reported_citation or "",
                    doc.extracted_text or "",
                ]
            )
            if not _matches_query_expression(haystack, q.strip()):
                continue

        snippet, para_num = _extract_snippet(judgment.paragraphs, q)
        matched.append((judgment, court, snippet, para_num))

    total = len(matched)
    start = (page - 1) * page_size
    return matched[start : start + page_size], total


def find_similar_judgments_by_metadata(
    db: Session,
    *,
    judgment_id: uuid.UUID | None = None,
    query_text: str | None = None,
    limit: int = 10,
) -> list[tuple[Judgment, Court, list[str], str, int | None]]:
    """Find comparable published judgments via shared statutes, Articles, and keywords."""
    target_articles: set[str] = set()
    target_sections: set[str] = set()
    target_keywords: set[str] = set()

    if judgment_id is not None:
        anchor = db.execute(
            select(Judgment, Document)
            .join(Document, Document.id == Judgment.document_id)
            .where(Judgment.id == judgment_id)
        ).first()
        if anchor is None or not _is_judgment_public(anchor[0], anchor[1]):
            raise AppError(
                code="judgment_not_found",
                message="Published reference judgment not found.",
                status_code=404,
            )
        target_articles = set(anchor[0].articles_referenced or [])
        target_sections = set(anchor[0].sections_referenced or [])
    elif query_text:
        refs = extract_judgment_references(query_text)
        target_articles = set(refs.articles)
        target_sections = set(refs.sections)
        target_keywords = {w.lower() for w in re.findall(r"[A-Za-z]{4,}", query_text)}

    rows = (
        db.execute(
            select(Judgment, Document, Court)
            .join(Document, Document.id == Judgment.document_id)
            .join(Court, Court.id == Judgment.court_id)
            .options(joinedload(Judgment.paragraphs))
            .where(
                Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
                Judgment.verification_status.in_(("approved", "published")),
            )
        )
        .unique()
        .all()
    )

    scored: list[tuple[int, Judgment, Court, list[str], str, int | None]] = []
    for judgment, doc, court in rows:
        if judgment_id is not None and judgment.id == judgment_id:
            continue
        reasons: list[str] = []
        overlap_score = 0

        shared_arts = sorted(target_articles.intersection(judgment.articles_referenced or []))
        if shared_arts:
            overlap_score += len(shared_arts) * 3
            reasons.append(f"Shared Articles: {', '.join(shared_arts)}")

        shared_secs = sorted(target_sections.intersection(judgment.sections_referenced or []))
        if shared_secs:
            overlap_score += len(shared_secs) * 3
            reasons.append(f"Shared Sections: {', '.join(shared_secs)}")

        if target_keywords:
            text_lower = f"{judgment.case_title} {doc.extracted_text or ''}".lower()
            matched_kw = sorted(kw for kw in target_keywords if kw in text_lower)[:5]
            if matched_kw:
                overlap_score += len(matched_kw)
                reasons.append(f"Matching terms: {', '.join(matched_kw)}")

        if overlap_score > 0:
            snippet, para_num = _extract_snippet(judgment.paragraphs, query_text)
            scored.append((overlap_score, judgment, court, reasons, snippet, para_num))

    scored.sort(key=lambda item: item[0], reverse=True)
    return [(j, c, r, s, p) for _, j, c, r, s, p in scored[:limit]]
