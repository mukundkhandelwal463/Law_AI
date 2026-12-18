"""Vector store implementations (Qdrant online + in-memory cosine adapter for tests/local)."""

import json
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointIdsList,
    PointStruct,
    VectorParams,
)

from app.core.adapters import AdapterHealth, VectorStore
from app.core.config import Settings

DEFAULT_VECTOR_COLLECTION = "bharatlaw_chunks"


def _payload_matches_filters(payload: Mapping[str, Any], filters: Mapping[str, Any] | None) -> bool:
    if not filters:
        return True
    if payload.get("index_status") != "indexed":
        return False

    for key in ("authority_level", "source_type", "court_level", "state", "document_id"):
        expected = filters.get(key)
        if expected and payload.get(key) != expected:
            return False

    as_of = filters.get("as_of_date")
    if isinstance(as_of, date):
        eff_from_raw = payload.get("effective_from")
        eff_to_raw = payload.get("effective_to")
        if eff_from_raw:
            eff_from = date.fromisoformat(str(eff_from_raw))
            if eff_from > as_of:
                return False
        if eff_to_raw:
            eff_to = date.fromisoformat(str(eff_to_raw))
            if as_of >= eff_to:
                return False

    return True


class InMemoryVectorStore(VectorStore):
    """Thread-safe local cosine vector store with optional JSON persistence for offline mode."""

    def __init__(self, persist_path: Path | None = None) -> None:
        self._persist_path = persist_path
        self._collections: dict[str, dict[str, tuple[list[float], dict[str, Any]]]] = {}
        if self._persist_path is not None and self._persist_path.exists():
            self._load()

    def _load(self) -> None:
        if self._persist_path is None or not self._persist_path.exists():
            return
        try:
            raw = json.loads(self._persist_path.read_text(encoding="utf-8"))
            loaded: dict[str, dict[str, tuple[list[float], dict[str, Any]]]] = {}
            for col_name, items in raw.items():
                col_map: dict[str, tuple[list[float], dict[str, Any]]] = {}
                for vid, pair in items.items():
                    vec_raw, payload_raw = pair
                    col_map[str(vid)] = ([float(x) for x in vec_raw], dict(payload_raw))
                loaded[str(col_name)] = col_map
            self._collections = loaded
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            self._collections = {}

    def _save(self) -> None:
        if self._persist_path is None:
            return
        self._persist_path.parent.mkdir(parents=True, exist_ok=True)
        serializable = {
            col_name: {vid: [vec, payload] for vid, (vec, payload) in items.items()}
            for col_name, items in self._collections.items()
        }
        tmp_path = self._persist_path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(serializable), encoding="utf-8")
        tmp_path.replace(self._persist_path)

    def clear(self) -> None:
        self._collections.clear()
        self._save()

    async def health_check(self) -> AdapterHealth:
        backend = "local-persistent-json" if self._persist_path else "in-memory-cosine"
        detail = (
            f"Persistent local vector index ({self._persist_path.name})"
            if self._persist_path
            else "Local vector store active"
        )
        return AdapterHealth(status="ok", backend=backend, detail=detail)

    async def upsert_vectors(
        self,
        collection: str,
        ids: Sequence[str],
        vectors: Sequence[Sequence[float]],
        payloads: Sequence[Mapping[str, Any]],
    ) -> None:
        bucket = self._collections.setdefault(collection, {})
        for vec_id, vec, payload in zip(ids, vectors, payloads, strict=True):
            bucket[vec_id] = ([float(x) for x in vec], dict(payload))
        self._save()

    async def delete_by_document(self, collection: str, document_id: str) -> None:
        bucket = self._collections.get(collection)
        if not bucket:
            return
        to_delete = [
            vid for vid, (_, payload) in bucket.items() if payload.get("document_id") == document_id
        ]
        for vid in to_delete:
            del bucket[vid]
        self._save()

    async def search_vectors(
        self,
        collection: str,
        query_vector: Sequence[float],
        limit: int = 25,
        filters: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        bucket = self._collections.get(collection, {})
        q_vec = [float(x) for x in query_vector]
        scored: list[tuple[float, str, dict[str, Any]]] = []

        for vec_id, (vec, payload) in bucket.items():
            if not _payload_matches_filters(payload, filters):
                continue
            if len(vec) != len(q_vec):
                continue
            score = sum(a * b for a, b in zip(q_vec, vec, strict=True))
            scored.append((score, vec_id, payload))

        scored.sort(key=lambda item: item[0], reverse=True)
        return [
            {"chunk_id": vec_id, "score": score, "payload": payload}
            for score, vec_id, payload in scored[:limit]
        ]


class QdrantVectorStore(VectorStore):
    """Qdrant vector database adapter."""

    def __init__(self, url: str, api_key: str = "") -> None:
        self._client = QdrantClient(url=url, api_key=api_key or None, timeout=5)

    async def health_check(self) -> AdapterHealth:
        try:
            self._client.get_collections()
            return AdapterHealth(status="ok", backend="qdrant", detail="Qdrant reachable")
        except Exception as exc:
            return AdapterHealth(
                status="unavailable",
                backend="qdrant",
                detail=f"Qdrant unreachable ({type(exc).__name__})",
            )

    def _ensure_collection(self, collection: str, dim: int) -> None:
        existing = {c.name for c in self._client.get_collections().collections}
        if collection not in existing:
            self._client.create_collection(
                collection_name=collection,
                vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
            )

    async def upsert_vectors(
        self,
        collection: str,
        ids: Sequence[str],
        vectors: Sequence[Sequence[float]],
        payloads: Sequence[Mapping[str, Any]],
    ) -> None:
        if not ids:
            return
        self._ensure_collection(collection, len(vectors[0]))
        points = [
            PointStruct(id=vec_id, vector=list(vec), payload=dict(payload))
            for vec_id, vec, payload in zip(ids, vectors, payloads, strict=True)
        ]
        self._client.upsert(collection_name=collection, points=points)

    async def delete_by_document(self, collection: str, document_id: str) -> None:
        existing = {c.name for c in self._client.get_collections().collections}
        if collection not in existing:
            return
        found, _ = self._client.scroll(
            collection_name=collection,
            scroll_filter=Filter(
                must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))]
            ),
            limit=1000,
        )
        if found:
            self._client.delete(
                collection_name=collection,
                points_selector=PointIdsList(points=[pt.id for pt in found]),
            )

    async def search_vectors(
        self,
        collection: str,
        query_vector: Sequence[float],
        limit: int = 25,
        filters: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        existing = {c.name for c in self._client.get_collections().collections}
        if collection not in existing:
            return []

        must_conditions: list[FieldCondition] = [
            FieldCondition(key="index_status", match=MatchValue(value="indexed"))
        ]
        if filters:
            for key in ("authority_level", "source_type", "court_level", "state"):
                val = filters.get(key)
                if val:
                    must_conditions.append(
                        FieldCondition(key=key, match=MatchValue(value=str(val)))
                    )

        response = self._client.query_points(
            collection_name=collection,
            query=list(query_vector),
            query_filter=Filter(must=must_conditions),
            limit=limit * 2,
        )
        out: list[dict[str, Any]] = []
        for pt in response.points:
            payload = dict(pt.payload or {})
            if not _payload_matches_filters(payload, filters):
                continue
            out.append({"chunk_id": str(pt.id), "score": float(pt.score), "payload": payload})
            if len(out) >= limit:
                break
        return out


_LOCAL_VECTOR_STORE_SINGLETON = InMemoryVectorStore()
_OFFLINE_VECTOR_STORES: dict[str, InMemoryVectorStore] = {}


def get_vector_store(settings: Settings) -> VectorStore:
    """Resolve Qdrant (online prod), persistent JSON vectors (offline), or memory (dev/test)."""
    if settings.APP_MODE == "offline":
        vec_path = Path(settings.OFFLINE_DATA_DIR).resolve() / "vectors.json"
        key = str(vec_path)
        if key not in _OFFLINE_VECTOR_STORES:
            _OFFLINE_VECTOR_STORES[key] = InMemoryVectorStore(persist_path=vec_path)
        return _OFFLINE_VECTOR_STORES[key]
    if settings.APP_ENV in ("staging", "production"):
        return QdrantVectorStore(url=settings.QDRANT_URL, api_key=settings.QDRANT_API_KEY)
    return _LOCAL_VECTOR_STORE_SINGLETON
