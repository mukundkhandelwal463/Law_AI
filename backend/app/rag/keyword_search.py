"""KeywordSearch implementation using PostgreSQL FTS or SQLite lexical scoring."""

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.adapters import AdapterHealth, KeywordSearch
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.rag.models import Chunk, IndexStatus

_WORD_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


class SqlKeywordSearch(KeywordSearch):
    """Relational full-text search over indexed chunks joined to approved Documents."""

    def __init__(self, db: Session) -> None:
        self.db = db

    async def health_check(self) -> AdapterHealth:
        dialect = self.db.bind.dialect.name if self.db.bind is not None else "sql"
        return AdapterHealth(
            status="ok",
            backend=f"{dialect}-fts",
            detail="Keyword search ready",
        )

    async def search(
        self, query: str, limit: int = 25, filters: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        cleaned = query.strip()
        if not cleaned:
            return []

        stmt = (
            select(Chunk, Document)
            .join(Document, Document.id == Chunk.document_id)
            .where(
                Chunk.index_status == IndexStatus.INDEXED.value,
                Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
            )
        )

        if filters:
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

        dialect = self.db.bind.dialect.name if self.db.bind is not None else "sqlite"
        if dialect == "postgresql":
            ts_vec = func.to_tsvector("simple", Chunk.text)
            ts_query = func.websearch_to_tsquery("simple", cleaned)
            rank_expr = func.ts_rank_cd(ts_vec, ts_query)
            pg_rows = self.db.execute(
                stmt.add_columns(rank_expr.label("rank"))
                .where(ts_vec.op("@@")(ts_query))
                .order_by(rank_expr.desc())
                .limit(limit)
            ).all()
            return [
                {
                    "chunk_id": str(chunk.id),
                    "score": float(rank),
                    "chunk": chunk,
                    "document": doc,
                }
                for chunk, doc, rank in pg_rows
            ]

        # SQLite / offline deterministic BM25-like lexical scoring
        rows = self.db.execute(stmt).all()
        q_tokens = [tok.lower() for tok in _WORD_RE.findall(cleaned) if len(tok) > 1]
        if not q_tokens:
            q_tokens = [cleaned.lower()]
        q_lower = cleaned.lower()

        scored: list[tuple[float, Chunk, Document]] = []
        for chunk, doc in rows:
            haystack = f"{chunk.heading_path} {chunk.text}".lower()
            term_hits = sum(1 for tok in q_tokens if tok in haystack)
            if term_hits == 0:
                continue
            tf_score = sum(haystack.count(tok) for tok in q_tokens) / max(10, chunk.token_count)
            coverage = term_hits / len(q_tokens)
            phrase_bonus = 1.5 if q_lower in haystack else 0.0
            score = coverage * 2.0 + tf_score + phrase_bonus
            scored.append((score, chunk, doc))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {
                "chunk_id": str(chunk.id),
                "score": score,
                "chunk": chunk,
                "document": doc,
            }
            for score, chunk, doc in scored[:limit]
        ]
