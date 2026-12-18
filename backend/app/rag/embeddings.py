"""Embedding provider implementations (BGE-M3 HTTP endpoint + deterministic local fallback)."""

import hashlib
import math
import re
from collections.abc import Sequence

import httpx

from app.core.adapters import AdapterHealth, EmbeddingProvider
from app.core.config import Settings

_TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


class LocalDeterministicEmbeddingProvider(EmbeddingProvider):
    """Offline/CPU-safe deterministic dense embedding using hashed tokens and char trigrams.

    Supports both English and Devanagari Unicode script cleanly for local dev and CI.
    """

    model_name = "local-hashed-bge-fallback-256d"

    def __init__(self, dimension: int = 256) -> None:
        self.dimension = dimension

    async def health_check(self) -> AdapterHealth:
        return AdapterHealth(
            status="ok",
            backend=self.model_name,
            detail=f"Local deterministic {self.dimension}d embeddings active",
        )

    def embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        lowered = text.lower()
        tokens = _TOKEN_RE.findall(lowered)

        for tok in tokens:
            self._accumulate(vec, f"w:{tok}", 2.0)
            if len(tok) >= 3:
                for i in range(len(tok) - 2):
                    self._accumulate(vec, f"g:{tok[i : i + 3]}", 0.5)

        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0.0:
            return vec
        return [v / norm for v in vec]

    def _accumulate(self, vec: list[float], feature: str, weight: float) -> None:
        digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
        val = int.from_bytes(digest, "little")
        idx = val % self.dimension
        sign = 1.0 if ((val >> 16) & 1) == 0 else -1.0
        vec[idx] += sign * weight

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed_single(t) for t in texts]


class HttpBgeEmbeddingProvider(EmbeddingProvider):
    """Remote self-hosted BGE-M3 embedding HTTP client (TEI / vLLM / FastAPI)."""

    def __init__(self, base_url: str, model_name: str = "BAAI/bge-m3") -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name

    async def health_check(self) -> AdapterHealth:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/health")
            if resp.status_code == 200:
                return AdapterHealth(status="ok", backend="bge-m3-http", detail="Reachable")
            return AdapterHealth(
                status="unavailable",
                backend="bge-m3-http",
                detail=f"HTTP {resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return AdapterHealth(
                status="unavailable",
                backend="bge-m3-http",
                detail=f"Unreachable ({type(exc).__name__})",
            )

    async def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/embed",
                json={"inputs": list(texts)},
            )
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list):
                return [[float(x) for x in row] for row in data]
            if isinstance(data, dict) and "data" in data:
                return [[float(x) for x in item["embedding"]] for item in data["data"]]
            raise ValueError("Unexpected embedding service response schema")


def get_embedding_provider(settings: Settings) -> EmbeddingProvider:
    """Resolve configured embedding provider (HTTP BGE-M3 when URL set, else local)."""
    if settings.EMBEDDING_URL.strip():
        return HttpBgeEmbeddingProvider(
            base_url=settings.EMBEDDING_URL,
            model_name=settings.EMBEDDING_PROVIDER,
        )
    return LocalDeterministicEmbeddingProvider()
