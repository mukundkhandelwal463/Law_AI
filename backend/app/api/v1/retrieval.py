"""Hybrid legal search, admin reindexing, and benchmark runner routes."""

import asyncio
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.auth.models import User, UserRole
from app.core.adapters import EmbeddingProvider, RerankProvider, VectorStore
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.ingestion.models import Document
from app.rag.benchmark import BenchmarkCase, load_benchmark_cases, run_retrieval_benchmark
from app.rag.embeddings import get_embedding_provider
from app.rag.indexer import reindex_document
from app.rag.keyword_search import SqlKeywordSearch
from app.rag.reranker import get_rerank_provider
from app.rag.retriever import retrieve_hybrid
from app.rag.vector_store import get_vector_store
from app.schemas.retrieval import (
    BenchmarkCaseResultResponse,
    BenchmarkReportResponse,
    BenchmarkRequest,
    LegalSearchRequest,
    LegalSearchResponse,
    QueryAnalysisResponse,
    ReindexResponse,
    RetrievalHitResponse,
)

retrieval_public_router = APIRouter(tags=["legal-retrieval"])
retrieval_admin_router = APIRouter(prefix="/admin", tags=["admin-retrieval"])

REVIEWER_ROLES = (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN)
DEFAULT_BENCHMARK_MANIFEST = (
    Path(__file__).resolve().parents[4] / "eval" / "benchmark" / "retrieval_eval_v1.json"
)


def _load_default_benchmark_cases() -> list[BenchmarkCase]:
    if not DEFAULT_BENCHMARK_MANIFEST.exists():
        raise AppError(
            code="benchmark_manifest_missing",
            message="Default retrieval benchmark manifest not found.",
            status_code=404,
        )
    return load_benchmark_cases(DEFAULT_BENCHMARK_MANIFEST)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def get_embedder_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EmbeddingProvider:
    return get_embedding_provider(settings)


def get_vector_store_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> VectorStore:
    return get_vector_store(settings)


def get_reranker_dep(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RerankProvider:
    return get_rerank_provider(settings)


@retrieval_public_router.post(
    "/legal/search",
    response_model=LegalSearchResponse,
    summary="Global hybrid legal search across approved Constitution, Acts, judgments, and books",
)
async def legal_hybrid_search(
    payload: LegalSearchRequest,
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(get_vector_store_dep)],
    reranker: Annotated[RerankProvider, Depends(get_reranker_dep)],
) -> LegalSearchResponse:
    """Run hybrid exact + keyword + vector search with RRF fusion and authority reranking."""
    outcome = await retrieve_hybrid(
        db,
        query=payload.query,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=SqlKeywordSearch(db),
        reranker=reranker,
        as_of_date=payload.as_of_date,
        source_type=payload.source_type,
        authority_level=payload.authority_level,
        court_level=payload.court_level,
        state=payload.state,
        top_k=payload.top_k,
    )
    return LegalSearchResponse(
        analysis=QueryAnalysisResponse(**asdict(outcome.analysis)),
        hits=[RetrievalHitResponse(**asdict(h)) for h in outcome.hits],
        warnings=outcome.warnings,
    )


@retrieval_admin_router.post(
    "/documents/{document_id}/reindex",
    response_model=ReindexResponse,
    summary="Chunk, embed, and index an approved document (or purge if unapproved)",
)
async def admin_reindex_document(
    document_id: uuid.UUID,
    request: Request,
    actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(get_vector_store_dep)],
) -> ReindexResponse:
    """Rebuild search chunks & vectors for a document (strictly gated by status)."""
    count = await reindex_document(
        db,
        document_id=document_id,
        embedder=embedder,
        vector_store=vector_store,
        actor_id=actor.id,
        request_id=_request_id(request),
    )
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one()
    return ReindexResponse(
        document_id=doc.id,
        chunks_indexed=count,
        status=doc.status,
    )


@retrieval_admin_router.post(
    "/rag/benchmark",
    response_model=BenchmarkReportResponse,
    summary="Run hybrid retrieval benchmark reporting Recall@10 and failures by type",
)
async def admin_run_benchmark(
    payload: BenchmarkRequest,
    _actor: Annotated[User, Depends(require_roles(*REVIEWER_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    embedder: Annotated[EmbeddingProvider, Depends(get_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(get_vector_store_dep)],
    reranker: Annotated[RerankProvider, Depends(get_reranker_dep)],
) -> BenchmarkReportResponse:
    """Execute retrieval evaluation suite and return Recall@10 + failures by type."""
    if payload.cases is not None:
        cases = [
            BenchmarkCase(
                case_id=c.case_id,
                category=c.category,
                query=c.query,
                as_of_date=c.as_of_date,
                expected_substrings=c.expected_substrings,
                expect_unanswerable=c.expect_unanswerable,
                notes=c.notes,
            )
            for c in payload.cases
        ]
    else:
        cases = await asyncio.to_thread(_load_default_benchmark_cases)

    report = await run_retrieval_benchmark(
        db,
        cases=cases,
        embedder=embedder,
        vector_store=vector_store,
        keyword_search=SqlKeywordSearch(db),
        reranker=reranker,
        top_k=payload.top_k,
    )
    return BenchmarkReportResponse(
        total_cases=report.total_cases,
        passed_cases=report.passed_cases,
        recall_at_10=report.recall_at_10,
        mrr=report.mrr,
        primary_authority_top1_rate=report.primary_authority_top1_rate,
        failures_by_type=report.failures_by_type,
        results=[BenchmarkCaseResultResponse(**asdict(r)) for r in report.results],
    )
