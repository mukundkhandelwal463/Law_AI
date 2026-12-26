"""Hybrid legal retrieval: exact SQL + keyword + vector search, RRF fusion, and reranking."""

import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.adapters import EmbeddingProvider, KeywordSearch, RerankProvider, VectorStore
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.judgments.models import Judgment
from app.rag.models import Chunk, IndexStatus
from app.rag.query_understanding import QueryAnalysis, analyze_query
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION

RRF_K = 60


@dataclass
class RetrievalHit:
    """Single retrieved source passage with full legal provenance."""

    chunk_id: uuid.UUID
    document_id: uuid.UUID
    title: str
    source_type: str
    authority_level: str
    court_level: str | None
    state: str | None
    heading_path: str
    provision_number: str | None
    page_from: int | None
    page_to: int | None
    para_from: int | None
    para_to: int | None
    effective_from: date | None
    effective_to: date | None
    decision_date: date | None
    text: str
    score: float
    match_sources: list[str]
    source_url: str | None
    status: str
    citation_label: str | None = None


@dataclass
class RetrievalOutcome:
    """Complete output from the hybrid retrieval pipeline."""

    analysis: QueryAnalysis
    hits: list[RetrievalHit] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _exact_sql_lookup(
    db: Session,
    *,
    analysis: QueryAnalysis,
    filters: dict[str, Any],
    limit: int = 20,
) -> list[tuple[Chunk, Document]]:
    """Lookup exact Articles, Sections, and judgment citations directly from SQL."""
    if not (analysis.articles or analysis.sections or analysis.citations):
        return []

    stmt = (
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.index_status == IndexStatus.INDEXED.value,
            Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
        )
    )
    if filters.get("authority_level"):
        stmt = stmt.where(Chunk.authority_level == str(filters["authority_level"]))
    if filters.get("source_type"):
        stmt = stmt.where(Chunk.source_type == str(filters["source_type"]))
    if filters.get("court_level"):
        stmt = stmt.where(Chunk.court_level == str(filters["court_level"]))
    if filters.get("state"):
        stmt = stmt.where(Chunk.state == str(filters["state"]))

    as_of = filters.get("as_of_date")
    if isinstance(as_of, date):
        stmt = stmt.where(
            or_(Chunk.effective_from.is_(None), Chunk.effective_from <= as_of),
            or_(Chunk.effective_to.is_(None), Chunk.effective_to > as_of),
        )

    predicates = []
    prov_nums = list(set(analysis.articles + analysis.sections))
    if prov_nums:
        predicates.append(Chunk.provision_number.in_(prov_nums))
    for cit in analysis.citations:
        predicates.append(Chunk.heading_path.ilike(f"%{cit}%"))

    if not predicates:
        return []

    stmt = stmt.where(or_(*predicates)).limit(limit)
    return [(chunk, doc) for chunk, doc in db.execute(stmt).all()]


async def retrieve_hybrid(
    db: Session,
    *,
    query: str,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    keyword_search: KeywordSearch,
    reranker: RerankProvider,
    as_of_date: date | None = None,
    source_type: str | None = None,
    authority_level: str | None = None,
    court_level: str | None = None,
    state: str | None = None,
    top_k: int = 10,
    min_score: float = 0.0,
    collection: str = DEFAULT_VECTOR_COLLECTION,
) -> RetrievalOutcome:
    """Execute hybrid retrieval with RRF fusion, reranking, and primary authority priority."""
    analysis = analyze_query(query, explicit_as_of_date=as_of_date)
    effective_date = analysis.detected_event_date

    filters: dict[str, Any] = {}
    if effective_date is not None:
        filters["as_of_date"] = effective_date
    if source_type:
        filters["source_type"] = source_type
    if authority_level:
        filters["authority_level"] = authority_level
    if court_level:
        filters["court_level"] = court_level
    if state:
        filters["state"] = state

    # 1. Exact SQL Lookup
    exact_rows = _exact_sql_lookup(db, analysis=analysis, filters=filters, limit=20)
    # 2. Keyword Search
    kw_results = await keyword_search.search(query, limit=30, filters=filters)
    # 3. Vector Search
    q_vec = (await embedder.embed_texts([query]))[0]
    vec_results = await vector_store.search_vectors(
        collection=collection,
        query_vector=q_vec,
        limit=30,
        filters=filters,
    )

    # Track RRF scores & candidate origins
    rrf_scores: dict[str, float] = {}
    origins: dict[str, set[str]] = {}

    for rank, (chunk, _doc) in enumerate(exact_rows, start=1):
        cid = str(chunk.id)
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.4 / (RRF_K + rank)
        origins.setdefault(cid, set()).add("exact")

    for rank, item in enumerate(kw_results, start=1):
        cid = str(item["chunk_id"])
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (RRF_K + rank)
        origins.setdefault(cid, set()).add("keyword")

    for rank, item in enumerate(vec_results, start=1):
        cid = str(item["chunk_id"])
        rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (RRF_K + rank)
        origins.setdefault(cid, set()).add("vector")

    if not rrf_scores:
        return RetrievalOutcome(analysis=analysis, hits=[], warnings=list(analysis.warnings))

    top_50_ids = [
        uuid.UUID(cid)
        for cid, _ in sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)[:50]
    ]

    # Re-fetch authoritative rows from DB ensuring approved/published & temporal guard
    db_stmt = (
        select(Chunk, Document)
        .join(Document, Document.id == Chunk.document_id)
        .where(
            Chunk.id.in_(top_50_ids),
            Chunk.index_status == IndexStatus.INDEXED.value,
            Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
        )
    )
    if effective_date is not None:
        db_stmt = db_stmt.where(
            or_(Chunk.effective_from.is_(None), Chunk.effective_from <= effective_date),
            or_(Chunk.effective_to.is_(None), Chunk.effective_to > effective_date),
        )

    db_rows = db.execute(db_stmt).all()
    if not db_rows:
        return RetrievalOutcome(analysis=analysis, hits=[], warnings=list(analysis.warnings))

    # Preserve top-50 order for reranking
    row_by_id = {str(chunk.id): (chunk, doc) for chunk, doc in db_rows}
    candidates: list[tuple[Chunk, Document]] = [
        row_by_id[str(cid)] for cid in top_50_ids if str(cid) in row_by_id
    ]

    reranked = await reranker.rerank(
        query,
        [f"{c.heading_path}\n{c.text}" for c, _ in candidates],
        top_k=len(candidates),
    )

    # Combine RRF + rerank score, with primary-authority boost ahead of secondary commentary
    judgment_ids = [c.judgment_id for c, _ in candidates if c.judgment_id is not None]
    citation_by_judgment: dict[uuid.UUID, str | None] = {}
    if judgment_ids:
        j_rows = db.execute(select(Judgment).where(Judgment.id.in_(judgment_ids))).scalars().all()
        for j in j_rows:
            citation_by_judgment[j.id] = j.neutral_citation or j.reported_citation or j.case_number

    scored_hits: list[tuple[float, RetrievalHit]] = []
    for idx, rerank_score in reranked:
        chunk, doc = candidates[idx]
        cid = str(chunk.id)
        is_exact = "exact" in origins.get(cid, set())
        if min_score > 0.0 and not is_exact and rerank_score < min_score:
            continue
        base_rrf = rrf_scores.get(cid, 0.0)
        authority_bonus = 0.25 if chunk.authority_level == "primary" else 0.0
        exact_bonus = 0.30 if is_exact else 0.0
        combined = round(rerank_score + base_rrf * 10.0 + authority_bonus + exact_bonus, 4)

        cit_label = citation_by_judgment.get(chunk.judgment_id) if chunk.judgment_id else None
        hit = RetrievalHit(
            chunk_id=chunk.id,
            document_id=doc.id,
            title=doc.title,
            source_type=chunk.source_type,
            authority_level=chunk.authority_level,
            court_level=chunk.court_level,
            state=chunk.state,
            heading_path=chunk.heading_path,
            provision_number=chunk.provision_number,
            page_from=chunk.page_from,
            page_to=chunk.page_to,
            para_from=chunk.para_from,
            para_to=chunk.para_to,
            effective_from=chunk.effective_from,
            effective_to=chunk.effective_to,
            decision_date=chunk.decision_date,
            text=chunk.text,
            score=combined,
            match_sources=sorted(origins.get(cid, set())),
            source_url=doc.source_url,
            status=doc.status,
            citation_label=cit_label,
        )
        scored_hits.append((combined, hit))

    scored_hits.sort(
        key=lambda item: (
            0 if item[1].authority_level == "primary" else 1,
            -item[0],
        )
    )
    final_hits = [hit for _, hit in scored_hits[:top_k]]
    return RetrievalOutcome(analysis=analysis, hits=final_hits, warnings=list(analysis.warnings))
