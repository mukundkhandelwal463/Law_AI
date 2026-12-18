"""System health, readiness, and honest capability status schemas."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.core.adapters import AdapterHealth


class HealthResponse(BaseModel):
    """Liveness probe response."""

    status: Literal["ok"]
    app: str
    version: str
    environment: str
    timestamp: datetime


class ReadinessResponse(BaseModel):
    """Readiness probe aggregating database, cache, vector, and storage health."""

    status: Literal["ready", "degraded"]
    checks: dict[str, AdapterHealth]
    timestamp: datetime


class ModuleStatusItem(BaseModel):
    """Transparent status of a platform module."""

    key: str
    name: str
    phase: int
    status: Literal["active", "planned"]
    summary: str


class CorpusCounts(BaseModel):
    """Database-backed counts of currently published legal knowledge."""

    constitution_articles: int
    legislation_acts: int
    judgments: int
    books: int


class SystemStatusResponse(BaseModel):
    """Public platform architecture, corpus, and legal disclosure summary."""

    app: str
    version: str
    edition: Literal["online", "offline"]
    offline_ready_architecture: bool
    llm_mode: str
    corpus_counts: CorpusCounts
    modules: list[ModuleStatusItem]
    disclosures: list[str]
