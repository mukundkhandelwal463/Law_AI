"""Retrieval benchmark runner reporting Recall@10, MRR, and failures by type."""

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from sqlalchemy.orm import Session

from app.core.adapters import EmbeddingProvider, KeywordSearch, RerankProvider, VectorStore
from app.rag.retriever import retrieve_hybrid
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION


@dataclass(frozen=True)
class BenchmarkCase:
    """Single evaluation query with expected source passage criteria."""

    case_id: str
    category: str
    query: str
    as_of_date: date | None = None
    expected_substrings: list[str] = field(default_factory=list)
    expect_unanswerable: bool = False
    notes: str = ""


@dataclass(frozen=True)
class BenchmarkCaseResult:
    """Per-query evaluation outcome."""

    case_id: str
    category: str
    query: str
    passed: bool
    rank_of_first_match: int | None
    failure_type: str | None
    top_hit_title: str | None
    top_hit_authority: str | None
    top_hit_score: float | None


@dataclass(frozen=True)
class BenchmarkReport:
    """Aggregated hybrid retrieval benchmark metrics."""

    total_cases: int
    passed_cases: int
    recall_at_10: float
    mrr: float
    primary_authority_top1_rate: float
    failures_by_type: dict[str, int]
    results: list[BenchmarkCaseResult]


def load_benchmark_cases(path: Path) -> list[BenchmarkCase]:
    """Load structured benchmark cases from a JSON manifest."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    cases: list[BenchmarkCase] = []
    for item in raw:
        as_of_raw = item.get("as_of_date")
        cases.append(
            BenchmarkCase(
                case_id=str(item["case_id"]),
                category=str(item["category"]),
                query=str(item["query"]),
                as_of_date=date.fromisoformat(as_of_raw) if as_of_raw else None,
                expected_substrings=[str(s) for s in item.get("expected_substrings", [])],
                expect_unanswerable=bool(item.get("expect_unanswerable", False)),
                notes=str(item.get("notes", "")),
            )
        )
    return cases


async def run_retrieval_benchmark(
    db: Session,
    *,
    cases: list[BenchmarkCase],
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    keyword_search: KeywordSearch,
    reranker: RerankProvider,
    top_k: int = 10,
    collection: str = DEFAULT_VECTOR_COLLECTION,
) -> BenchmarkReport:
    """Execute benchmark queries and classify any retrieval misses by failure type."""
    results: list[BenchmarkCaseResult] = []
    failure_counts: Counter[str] = Counter()
    answerable_total = 0
    answerable_hits = 0
    rr_sum = 0.0
    primary_top1_candidates = 0
    primary_top1_hits = 0

    for case in cases:
        outcome = await retrieve_hybrid(
            db,
            query=case.query,
            embedder=embedder,
            vector_store=vector_store,
            keyword_search=keyword_search,
            reranker=reranker,
            as_of_date=case.as_of_date,
            top_k=top_k,
            collection=collection,
        )
        hits = outcome.hits
        top_hit = hits[0] if hits else None

        if case.expect_unanswerable:
            passed = len(hits) == 0 or (top_hit is not None and top_hit.score < 1.2)
            failure_type = None if passed else "unexpected_hit_on_unanswerable"
            if failure_type:
                failure_counts[failure_type] += 1
            results.append(
                BenchmarkCaseResult(
                    case_id=case.case_id,
                    category=case.category,
                    query=case.query,
                    passed=passed,
                    rank_of_first_match=None,
                    failure_type=failure_type,
                    top_hit_title=top_hit.title if top_hit else None,
                    top_hit_authority=top_hit.authority_level if top_hit else None,
                    top_hit_score=top_hit.score if top_hit else None,
                )
            )
            continue

        answerable_total += 1
        match_rank: int | None = None
        for rank, hit in enumerate(hits, start=1):
            haystack = f"{hit.heading_path} {hit.text}".lower()
            if all(sub.lower() in haystack for sub in case.expected_substrings):
                match_rank = rank
                break

        has_primary = any(h.authority_level == "primary" for h in hits)
        if has_primary:
            primary_top1_candidates += 1
            if top_hit and top_hit.authority_level == "primary":
                primary_top1_hits += 1

        if match_rank is not None:
            answerable_hits += 1
            rr_sum += 1.0 / match_rank
            if has_primary and top_hit and top_hit.authority_level != "primary":
                failure_type = "secondary_outranked_primary"
                failure_counts[failure_type] += 1
                passed = False
            else:
                failure_type = None
                passed = True
        else:
            passed = False
            failure_type = (
                "wrong_historical_version"
                if case.as_of_date is not None
                else "missing_expected_passage"
            )
            failure_counts[failure_type] += 1

        results.append(
            BenchmarkCaseResult(
                case_id=case.case_id,
                category=case.category,
                query=case.query,
                passed=passed,
                rank_of_first_match=match_rank,
                failure_type=failure_type,
                top_hit_title=top_hit.title if top_hit else None,
                top_hit_authority=top_hit.authority_level if top_hit else None,
                top_hit_score=top_hit.score if top_hit else None,
            )
        )

    passed_total = sum(1 for r in results if r.passed)
    recall_10 = round(answerable_hits / answerable_total, 4) if answerable_total else 1.0
    mrr = round(rr_sum / answerable_total, 4) if answerable_total else 1.0
    primary_rate = (
        round(primary_top1_hits / primary_top1_candidates, 4) if primary_top1_candidates else 1.0
    )

    return BenchmarkReport(
        total_cases=len(results),
        passed_cases=passed_total,
        recall_at_10=recall_10,
        mrr=mrr,
        primary_authority_top1_rate=primary_rate,
        failures_by_type=dict(failure_counts),
        results=results,
    )
