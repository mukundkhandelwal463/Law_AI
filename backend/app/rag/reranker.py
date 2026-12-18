"""Reranker implementations (HTTP BGE reranker + authority-aware lexical reranker)."""

import re
from collections.abc import Sequence

import httpx

from app.core.adapters import AdapterHealth, RerankProvider
from app.core.config import Settings

_TOKEN_RE = re.compile(r"[\w\u0900-\u097F]+", re.UNICODE)


class HeuristicLegalRerankProvider(RerankProvider):
    """Deterministic cross-match reranker preserving primary-over-secondary preference."""

    async def health_check(self) -> AdapterHealth:
        return AdapterHealth(
            status="ok",
            backend="heuristic-legal-reranker",
            detail="Local reranker active",
        )

    async def rerank(
        self, query: str, documents: Sequence[str], top_k: int = 12
    ) -> list[tuple[int, float]]:
        q_tokens = [tok.lower() for tok in _TOKEN_RE.findall(query) if len(tok) > 1]
        q_lower = query.lower().strip()
        scored: list[tuple[int, float]] = []

        for idx, doc_text in enumerate(documents):
            lowered = doc_text.lower()
            if not q_tokens:
                scored.append((idx, 0.0))
                continue
            hits = sum(1 for tok in q_tokens if tok in lowered)
            coverage = hits / len(q_tokens)
            exact_phrase = 0.35 if q_lower and q_lower in lowered else 0.0
            scored.append((idx, round(coverage + exact_phrase, 4)))

        scored.sort(key=lambda item: item[1], reverse=True)
        return scored[:top_k]


class HttpBgeRerankProvider(RerankProvider):
    """Remote self-hosted BGE reranker HTTP client."""

    def __init__(self, base_url: str, model_name: str = "BAAI/bge-reranker-v2-m3") -> None:
        self.base_url = base_url.rstrip("/")
        self.model_name = model_name

    async def health_check(self) -> AdapterHealth:
        try:
            async with httpx.AsyncClient(timeout=2.0) as client:
                resp = await client.get(f"{self.base_url}/health")
            if resp.status_code == 200:
                return AdapterHealth(status="ok", backend="bge-rerank-http", detail="Reachable")
            return AdapterHealth(
                status="unavailable",
                backend="bge-rerank-http",
                detail=f"HTTP {resp.status_code}",
            )
        except httpx.HTTPError as exc:
            return AdapterHealth(
                status="unavailable",
                backend="bge-rerank-http",
                detail=f"Unreachable ({type(exc).__name__})",
            )

    async def rerank(
        self, query: str, documents: Sequence[str], top_k: int = 12
    ) -> list[tuple[int, float]]:
        if not documents:
            return []
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(
                f"{self.base_url}/rerank",
                json={"query": query, "texts": list(documents)},
            )
            resp.raise_for_status()
            raw = resp.json()
            pairs = [(int(item["index"]), float(item["score"])) for item in raw]
            pairs.sort(key=lambda x: x[1], reverse=True)
            return pairs[:top_k]


def get_rerank_provider(settings: Settings) -> RerankProvider:
    """Resolve HTTP BGE reranker when configured, else local heuristic reranker."""
    if settings.RERANK_URL.strip():
        return HttpBgeRerankProvider(
            base_url=settings.RERANK_URL,
            model_name=settings.RERANK_PROVIDER,
        )
    return HeuristicLegalRerankProvider()
