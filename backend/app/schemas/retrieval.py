"""Pydantic v2 schemas for hybrid legal search, reindexing, and retrieval benchmarks."""

import uuid
from datetime import date

from pydantic import BaseModel, Field


class LegalSearchRequest(BaseModel):
    """Hybrid legal search request with jurisdiction and temporal filters."""

    query: str = Field(min_length=1, max_length=1000)
    as_of_date: date | None = None
    source_type: str | None = None
    authority_level: str | None = None
    court_level: str | None = None
    state: str | None = None
    top_k: int = Field(default=10, ge=1, le=25)


class QueryAnalysisResponse(BaseModel):
    """Detected query language and extracted legal entities."""

    language: str
    articles: list[str]
    sections: list[str]
    citations: list[str]
    detected_event_date: date | None
    is_criminal_query: bool
    warnings: list[str]


class RetrievalHitResponse(BaseModel):
    """Retrieved legal chunk with source provenance and primary/secondary separation."""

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
    citation_label: str | None


class LegalSearchResponse(BaseModel):
    """Hybrid search response separating query signals, hits, and warnings."""

    analysis: QueryAnalysisResponse
    hits: list[RetrievalHitResponse]
    warnings: list[str]


class ReindexResponse(BaseModel):
    """Outcome of reindexing or purging a document from hybrid search."""

    document_id: uuid.UUID
    chunks_indexed: int
    status: str


class BenchmarkCaseInput(BaseModel):
    """Optional inline benchmark case payload for API evaluation."""

    case_id: str
    category: str
    query: str
    as_of_date: date | None = None
    expected_substrings: list[str] = Field(default_factory=list)
    expect_unanswerable: bool = False
    notes: str = ""


class BenchmarkRequest(BaseModel):
    """Trigger retrieval evaluation against supplied cases or default benchmark manifest."""

    cases: list[BenchmarkCaseInput] | None = None
    top_k: int = Field(default=10, ge=1, le=25)


class BenchmarkCaseResultResponse(BaseModel):
    """Per-case evaluation output."""

    case_id: str
    category: str
    query: str
    passed: bool
    rank_of_first_match: int | None
    failure_type: str | None
    top_hit_title: str | None
    top_hit_authority: str | None
    top_hit_score: float | None


class BenchmarkReportResponse(BaseModel):
    """Aggregated retrieval benchmark report."""

    total_cases: int
    passed_cases: int
    recall_at_10: float
    mrr: float
    primary_authority_top1_rate: float
    failures_by_type: dict[str, int]
    results: list[BenchmarkCaseResultResponse]
