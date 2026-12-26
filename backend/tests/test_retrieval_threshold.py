"""Tests for retrieval min_score filtering (prevents irrelevant filler hits in v3)."""

import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.core.adapters import AdapterHealth, KeywordSearch, RerankProvider, VectorStore
from app.ingestion.models import Document, DocumentStatus, DocumentType, Source, SourceKind
from app.rag.embeddings import LocalDeterministicEmbeddingProvider
from app.rag.models import Chunk, IndexStatus
from app.rag.retriever import retrieve_hybrid
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker


class _FakeVectorStore(VectorStore):
    def __init__(self, hits: list[dict[str, object]]) -> None:
        self._hits = hits

    async def health_check(self) -> AdapterHealth:
        return AdapterHealth(status="ok", backend="fake", detail="ok")

    async def ensure_collection(self, collection: str, dimension: int) -> None:
        _ = (collection, dimension)

    async def upsert_vectors(
        self,
        collection: str,
        ids: list[str],
        vectors: list[list[float]],
        payloads: list[dict[str, object]],
    ) -> None:
        _ = (collection, ids, vectors, payloads)

    async def search_vectors(
        self,
        collection: str,
        query_vector: list[float],
        limit: int = 10,
        filters: dict[str, object] | None = None,
    ) -> list[dict[str, object]]:
        _ = (collection, query_vector, filters)
        return self._hits[:limit]

    async def delete_by_document(self, collection: str, document_id: str) -> None:
        _ = (collection, document_id)


class _EmptyKeywordSearch(KeywordSearch):
    async def health_check(self) -> AdapterHealth:
        return AdapterHealth(status="ok", backend="fake-kw", detail="ok")

    async def search(
        self,
        query: str,
        limit: int = 20,
        filters: dict[str, object] | None = None,
    ) -> list[dict[str, object]]:
        _ = (query, limit, filters)
        return []


class _ScoreMapReranker(RerankProvider):
    def __init__(self, scores: list[float]) -> None:
        self._scores = scores

    async def health_check(self) -> AdapterHealth:
        return AdapterHealth(status="ok", backend="fake-rerank", detail="ok")

    async def rerank(
        self, query: str, documents: list[str] | tuple[str, ...], top_k: int = 12
    ) -> list[tuple[int, float]]:
        _ = query
        pairs = [(i, self._scores[i]) for i in range(len(documents))]
        pairs.sort(key=lambda x: x[1], reverse=True)
        return pairs[:top_k]


@pytest.mark.anyio
async def test_min_score_drops_low_relevance_non_exact_hits(tmp_path: Path) -> None:
    import app.auth.models  # noqa: F401
    import app.books.models  # noqa: F401
    import app.judgments.models  # noqa: F401
    import app.legal.models  # noqa: F401
    from app.db.base import Base

    eng = create_engine(f"sqlite+pysqlite:///{(tmp_path / 't.db').as_posix()}")
    Base.metadata.create_all(eng)
    db = sessionmaker(bind=eng)()
    now = datetime.now(UTC)
    src = Source(
        name="Official Acts",
        source_kind=SourceKind.OFFICIAL.value,
        base_url="https://indiacode.nic.in/",
        licence="Public",
        requires_permission_record=False,
        last_checked=now,
        is_active=True,
    )
    db.add(src)
    db.flush()
    doc = Document(
        source_id=src.id,
        doc_type=DocumentType.LEGISLATION.value,
        authority_level="primary",
        title="Test Act",
        language="en",
        original_filename="test.txt",
        mime_type="text/plain",
        file_size_bytes=100,
        file_key="k1",
        sha256="a" * 64,
        retrieved_at=now,
        status=DocumentStatus.PUBLISHED.value,
        published_at=now,
    )
    db.add(doc)
    db.flush()
    c_good = Chunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        ordinal=1,
        source_type="legislation",
        authority_level="primary",
        heading_path="Motor Vehicles Act > Section 166",
        text="An application for compensation arising out of an accident.",
        token_count=9,
        embedding_model="local",
        index_status=IndexStatus.INDEXED.value,
    )
    c_filler = Chunk(
        id=uuid.uuid4(),
        document_id=doc.id,
        ordinal=2,
        source_type="legislation",
        authority_level="primary",
        heading_path="Minority Education Provision",
        text="Establishment of institutions for minority languages.",
        token_count=6,
        embedding_model="local",
        index_status=IndexStatus.INDEXED.value,
    )
    db.add_all([c_good, c_filler])
    db.commit()

    vec = _FakeVectorStore(
        [
            {"chunk_id": str(c_good.id), "score": 0.9},
            {"chunk_id": str(c_filler.id), "score": 0.1},
        ]
    )
    # Without threshold both return; with min_score=0.25 only c_good survives
    out_all = await retrieve_hybrid(
        db,
        query="motor accident claim compensation",
        embedder=LocalDeterministicEmbeddingProvider(),
        vector_store=vec,
        keyword_search=_EmptyKeywordSearch(),
        reranker=_ScoreMapReranker([0.82, 0.05]),
        min_score=0.0,
    )
    assert len(out_all.hits) == 2

    out_filtered = await retrieve_hybrid(
        db,
        query="motor accident claim compensation",
        embedder=LocalDeterministicEmbeddingProvider(),
        vector_store=vec,
        keyword_search=_EmptyKeywordSearch(),
        reranker=_ScoreMapReranker([0.82, 0.05]),
        min_score=0.25,
    )
    assert [h.chunk_id for h in out_filtered.hits] == [c_good.id]
    db.close()
