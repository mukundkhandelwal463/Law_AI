"""Adapter interfaces enabling online-first deployment and future offline Windows parity.

Domain logic depends strictly on these abstract interfaces rather than cloud-specific SDKs.
"""

from abc import ABC, abstractmethod
from collections.abc import AsyncIterator, Mapping, Sequence
from pathlib import Path
from typing import Any

import boto3
import httpx
from botocore.client import BaseClient
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import BaseModel


class AdapterHealth(BaseModel):
    """Health report returned by an infrastructure or AI service adapter."""

    status: str
    backend: str
    detail: str | None = None


class LLMProvider(ABC):
    """Abstract interface for self-hosted open-weight LLMs (vLLM, Ollama, llama.cpp)."""

    @abstractmethod
    async def health_check(self) -> AdapterHealth:
        """Check whether the configured self-hosted model endpoint is reachable."""

    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Generate a complete response from the self-hosted model."""

    @abstractmethod
    def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        """Stream response tokens from the self-hosted model."""


class EmbeddingProvider(ABC):
    """Abstract interface for open-weight embedding models (e.g., BGE-M3)."""

    @abstractmethod
    async def health_check(self) -> AdapterHealth:
        """Check embedding service readiness."""

    @abstractmethod
    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Encode input passages into dense vectors."""


class RerankProvider(ABC):
    """Abstract interface for cross-encoder reranking (e.g., BGE reranker)."""

    @abstractmethod
    async def health_check(self) -> AdapterHealth:
        """Check reranker service readiness."""

    @abstractmethod
    async def rerank(
        self, query: str, documents: Sequence[str], top_k: int = 12
    ) -> list[tuple[int, float]]:
        """Return (index, score) pairs ordered by relevance."""


class VectorStore(ABC):
    """Abstract interface for vector retrieval (Qdrant online, SQLite/local offline)."""

    @abstractmethod
    async def health_check(self) -> AdapterHealth:
        """Verify vector store connectivity."""

    @abstractmethod
    async def upsert_vectors(
        self,
        collection: str,
        ids: Sequence[str],
        vectors: Sequence[Sequence[float]],
        payloads: Sequence[Mapping[str, Any]],
    ) -> None:
        """Upsert chunk vectors and metadata."""

    @abstractmethod
    async def search_vectors(
        self,
        collection: str,
        query_vector: Sequence[float],
        limit: int = 25,
        filters: Mapping[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Search nearest neighbors subject to metadata filters."""

    @abstractmethod
    async def delete_by_document(self, collection: str, document_id: str) -> None:
        """Remove all indexed vectors associated with a document ID."""


class KeywordSearch(ABC):
    """Abstract interface for full-text search (PostgreSQL FTS online, SQLite FTS5 offline)."""

    @abstractmethod
    async def health_check(self) -> AdapterHealth:
        """Verify full-text search readiness."""

    @abstractmethod
    async def search(
        self, query: str, limit: int = 25, filters: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        """Execute keyword search with metadata filters."""


class ObjectStorage(ABC):
    """Abstract interface for document storage (MinIO/S3 online, local encrypted disk offline)."""

    @abstractmethod
    def health_check(self) -> AdapterHealth:
        """Check whether the storage target is accessible."""

    @abstractmethod
    def put_bytes(self, key: str, data: bytes, content_type: str) -> str:
        """Persist raw bytes under a normalized object key."""

    @abstractmethod
    def get_bytes(self, key: str) -> bytes:
        """Retrieve raw bytes for an object key."""

    @abstractmethod
    def delete_object(self, key: str) -> None:
        """Delete an object permanently."""


def _validate_safe_key(key: str) -> Path:
    """Prevent path traversal when mapping object keys onto a local root directory."""
    if not key or key.startswith(("/", "\\")):
        raise ValueError("Object key must be a non-empty relative path")
    candidate = Path(key)
    if ".." in candidate.parts:
        raise ValueError("Path traversal segments are forbidden in object keys")
    return candidate


class LocalFilesystemObjectStorage(ObjectStorage):
    """Local filesystem storage adapter for offline compatibility and isolated tests."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root = Path(root_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        rel = _validate_safe_key(key)
        resolved = (self.root / rel).resolve()
        if not resolved.is_relative_to(self.root):
            raise ValueError("Resolved path escapes storage root")
        return resolved

    def health_check(self) -> AdapterHealth:
        exists = self.root.exists() and self.root.is_dir()
        return AdapterHealth(
            status="ok" if exists else "unavailable",
            backend="local",
            detail="Local storage directory accessible" if exists else "Storage root missing",
        )

    def put_bytes(self, key: str, data: bytes, content_type: str) -> str:
        _ = content_type
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return key

    def get_bytes(self, key: str) -> bytes:
        target = self._resolve(key)
        return target.read_bytes()

    def delete_object(self, key: str) -> None:
        target = self._resolve(key)
        if target.exists():
            target.unlink()


class S3ObjectStorage(ObjectStorage):
    """S3-compatible object storage adapter (MinIO locally, S3 in cloud)."""

    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket: str,
        region: str = "ap-south-1",
    ) -> None:
        self.bucket = bucket
        self._client: BaseClient = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region,
        )

    def health_check(self) -> AdapterHealth:
        try:
            self._client.head_bucket(Bucket=self.bucket)
            return AdapterHealth(status="ok", backend="s3", detail="Bucket accessible")
        except (ClientError, BotoCoreError) as exc:
            return AdapterHealth(
                status="unavailable",
                backend="s3",
                detail=f"Bucket check failed ({type(exc).__name__})",
            )

    def put_bytes(self, key: str, data: bytes, content_type: str) -> str:
        _validate_safe_key(key)
        self._client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
        return key

    def get_bytes(self, key: str) -> bytes:
        _validate_safe_key(key)
        response = self._client.get_object(Bucket=self.bucket, Key=key)
        body = response["Body"].read()
        return bytes(body)

    def delete_object(self, key: str) -> None:
        _validate_safe_key(key)
        self._client.delete_object(Bucket=self.bucket, Key=key)


class QdrantHealthAdapter:
    """Lightweight HTTP readiness probe for Qdrant vector store."""

    def __init__(self, base_url: str, api_key: str = "") -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key

    async def health_check(self) -> AdapterHealth:
        headers = {"api-key": self.api_key} if self.api_key else {}
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/healthz", headers=headers)
            if resp.status_code == 200:
                return AdapterHealth(status="ok", backend="qdrant", detail="Qdrant reachable")
            return AdapterHealth(
                status="unavailable",
                backend="qdrant",
                detail=f"Qdrant returned HTTP {resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return AdapterHealth(
                status="unavailable",
                backend="qdrant",
                detail=f"Qdrant unreachable ({type(exc).__name__})",
            )
