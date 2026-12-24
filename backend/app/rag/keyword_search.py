"""KeywordSearch implementation using PostgreSQL FTS or SQLite lexical scoring."""

import re
from collections.abc import Mapping
from datetime import date
from typing import Any

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

from app.core.adapters import AdapterHealth, KeywordSearch
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.rag.models import Chunk, IndexStatus

_WORD_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "the",
        "and",
        "for",
        "are",
        "was",
        "were",
        "with",
        "that",
        "this",
        "from",
        "into",
        "under",
        "over",
        "any",
        "all",
        "his",
        "her",
        "their",
        "who",
        "what",
        "when",
        "where",
        "which",
        "while",
        "without",
        "based",
        "have",
        "has",
        "had",
        "not",
        "but",
        "can",
        "may",
        "will",
        "shall",
        "such",
        "other",
        "after",
        "before",
        "about",
    }
)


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

        # SQLite fast path: use FTS5 virtual table (`chunks_fts`) when built by ingestion CLI
        fts_hits = self._sqlite_fts5_search(cleaned, limit=limit, filters=filters)
        if fts_hits is not None:
            return fts_hits

        # SQLite / offline deterministic BM25-like lexical scoring fallback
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

    def _sqlite_fts5_search(
        self, cleaned: str, *, limit: int, filters: Mapping[str, Any] | None
    ) -> list[dict[str, Any]] | None:
        """Query optional SQLite FTS5 index `chunks_fts`; return None if not present."""
        import uuid

        exists = self.db.execute(
            text(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunks_fts' LIMIT 1"
            )
        ).first()
        if exists is None:
            return None

        raw_tokens = [tok.lower() for tok in _WORD_RE.findall(cleaned) if len(tok) > 1]
        tokens = [t for t in raw_tokens if t not in _STOPWORDS] or raw_tokens
        if not tokens:
            return []
        # Deduplicate preserving order and cap term count for crisp FTS5 OR matching
        deduped = list(dict.fromkeys(tokens))[:18]
        fts_query = " OR ".join(f'"{t.replace(chr(34), "")}"' for t in deduped)

        where_clauses = [
            "chunks_fts MATCH :fts_q",
            "c.index_status = :idx_status",
            "d.status IN ('approved', 'published')",
        ]
        params: dict[str, Any] = {
            "fts_q": fts_query,
            "idx_status": IndexStatus.INDEXED.value,
            "fetch_limit": max(limit * 4, 80),
        }
        if filters:
            if filters.get("authority_level"):
                where_clauses.append("c.authority_level = :authority_level")
                params["authority_level"] = str(filters["authority_level"])
            if filters.get("source_type"):
                where_clauses.append("c.source_type = :source_type")
                params["source_type"] = str(filters["source_type"])
            if filters.get("court_level"):
                where_clauses.append("c.court_level = :court_level")
                params["court_level"] = str(filters["court_level"])
            if filters.get("state"):
                where_clauses.append("c.state = :state")
                params["state"] = str(filters["state"])
            as_of = filters.get("as_of_date")
            if isinstance(as_of, date):
                where_clauses.append(
                    "(c.effective_from IS NULL OR c.effective_from <= :as_of)"
                )
                where_clauses.append("(c.effective_to IS NULL OR c.effective_to > :as_of)")
                params["as_of"] = as_of.isoformat()

        sql = text(
            "SELECT f.chunk_id, bm25(chunks_fts, 2.5, 1.0) AS rank_score "  # noqa: S608
            "FROM chunks_fts f "
            "JOIN chunks c ON c.id = f.chunk_id "
            "JOIN documents d ON d.id = c.document_id "
            f"WHERE {' AND '.join(where_clauses)} "
            "ORDER BY rank_score ASC "
            "LIMIT :fetch_limit"
        )
        raw_rows = self.db.execute(sql, params).all()
        if not raw_rows:
            return []

        hit_uuids: list[uuid.UUID] = []
        score_by_id: dict[str, float] = {}
        for cid_raw, bm25_val in raw_rows:
            try:
                parsed_id = uuid.UUID(str(cid_raw))
            except ValueError:
                continue
            hit_uuids.append(parsed_id)
            score_by_id[str(parsed_id)] = max(0.01, -float(bm25_val))

        if not hit_uuids:
            return []

        db_rows = self.db.execute(
            select(Chunk, Document)
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.id.in_(hit_uuids))
        ).all()
        row_map = {str(chunk.id): (chunk, doc) for chunk, doc in db_rows}
        ordered = sorted(
            (
                (score_by_id.get(cid, 0.0), row_map[cid][0], row_map[cid][1])
                for cid in row_map
            ),
            key=lambda item: item[0],
            reverse=True,
        )
        return [
            {
                "chunk_id": str(chunk.id),
                "score": score,
                "chunk": chunk,
                "document": doc,
            }
            for score, chunk, doc in ordered[:limit]
        ]
