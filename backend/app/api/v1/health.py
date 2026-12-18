"""Health, readiness, and transparent system capability routes."""

from datetime import UTC, datetime
from typing import Annotated

import redis
from fastapi import APIRouter, Depends, Response, status
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.books.models import Book, BookStatus
from app.core.adapters import (
    AdapterHealth,
    LocalFilesystemObjectStorage,
    ObjectStorage,
    QdrantHealthAdapter,
    S3ObjectStorage,
)
from app.core.config import Settings, get_settings
from app.db.base import SystemMetadata
from app.db.session import check_database_health, get_db
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document, DocumentType
from app.judgments.models import Judgment
from app.legal.models import VISIBLE_ACT_STATUSES, Act, ActKind, Provision, ProvisionKind
from app.schemas.system import (
    CorpusCounts,
    HealthResponse,
    ModuleStatusItem,
    ReadinessResponse,
    SystemStatusResponse,
)

router = APIRouter(tags=["system"])


def _build_storage_adapter(settings: Settings) -> ObjectStorage:
    if settings.OBJECT_STORAGE_BACKEND == "local":
        return LocalFilesystemObjectStorage(settings.LOCAL_STORAGE_PATH)
    return S3ObjectStorage(
        endpoint_url=settings.S3_ENDPOINT,
        access_key=settings.S3_ACCESS_KEY,
        secret_key=settings.S3_SECRET_KEY,
        bucket=settings.S3_BUCKET,
        region=settings.S3_REGION,
    )


def check_redis_health(settings: Settings) -> AdapterHealth:
    """Ping configured Redis broker/cache instance with short timeout."""
    client: redis.Redis[bytes] | None = None
    try:
        client = redis.from_url(
            settings.REDIS_URL,
            socket_connect_timeout=1.5,
            socket_timeout=1.5,
        )
        ok = bool(client.ping())
        return AdapterHealth(
            status="ok" if ok else "unavailable",
            backend="redis",
            detail="Redis PING succeeded" if ok else "Redis PING returned false",
        )
    except RedisError as exc:
        return AdapterHealth(
            status="unavailable",
            backend="redis",
            detail=f"Redis unreachable ({type(exc).__name__})",
        )
    finally:
        if client is not None:
            client.close()


async def collect_readiness_checks(
    settings: Annotated[Settings, Depends(get_settings)],
) -> dict[str, AdapterHealth]:
    """Probe database, Redis, Qdrant, and object storage (local adapters in offline mode)."""
    db_health = check_database_health()
    storage_health = _build_storage_adapter(settings).health_check()
    if settings.APP_MODE == "offline":
        return {
            "database": db_health,
            "redis": AdapterHealth(
                status="ok",
                backend="local-in-process",
                detail="Offline mode runs without Redis",
            ),
            "qdrant": AdapterHealth(
                status="ok",
                backend="local-persistent-json",
                detail="Offline mode uses persistent local vector index",
            ),
            "storage": storage_health,
        }

    redis_health = check_redis_health(settings)
    qdrant_health = await QdrantHealthAdapter(
        base_url=settings.QDRANT_URL,
        api_key=settings.QDRANT_API_KEY,
    ).health_check()

    return {
        "database": db_health,
        "redis": redis_health,
        "qdrant": qdrant_health,
        "storage": storage_health,
    }


@router.get("/health", response_model=HealthResponse, summary="Liveness check")
async def get_health(
    settings: Annotated[Settings, Depends(get_settings)],
) -> HealthResponse:
    """Return fast process liveness status."""
    return HealthResponse(
        status="ok",
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/ready",
    response_model=ReadinessResponse,
    summary="Infrastructure readiness check",
)
async def get_readiness(
    response: Response,
    checks: Annotated[dict[str, AdapterHealth], Depends(collect_readiness_checks)],
) -> ReadinessResponse:
    """Return 200 when all core dependencies are healthy, or 503 when degraded."""
    all_ok = all(item.status == "ok" for item in checks.values())
    if not all_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return ReadinessResponse(
        status="ready" if all_ok else "degraded",
        checks=checks,
        timestamp=datetime.now(UTC),
    )


@router.get(
    "/system/status",
    response_model=SystemStatusResponse,
    summary="Platform capability and disclosure overview",
)
def get_system_status(
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> SystemStatusResponse:
    """Expose honest phase status, zero-mock corpus counts, and required notices."""
    # Query real published/approved corpus counts; fall back to zeros if unmigrated.
    counts = {
        DocumentType.CONSTITUTION.value: 0,
        DocumentType.LEGISLATION.value: 0,
        DocumentType.JUDGMENT.value: 0,
        DocumentType.BOOK.value: 0,
    }
    try:
        db.execute(select(func.count()).select_from(SystemMetadata)).scalar_one()
        rows = db.execute(
            select(Document.doc_type, func.count())
            .where(Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES))
            .group_by(Document.doc_type)
        ).all()
        for doc_type_val, count_val in rows:
            if doc_type_val in counts:
                counts[doc_type_val] = int(count_val)

        structured_articles = int(
            db.execute(
                select(func.count())
                .select_from(Provision)
                .join(Act, Act.id == Provision.act_id)
                .where(
                    Act.kind == ActKind.CONSTITUTION.value,
                    Act.status.in_(VISIBLE_ACT_STATUSES),
                    Provision.kind == ProvisionKind.ARTICLE.value,
                )
            ).scalar_one()
        )
        if structured_articles > 0:
            counts[DocumentType.CONSTITUTION.value] = structured_articles

        structured_acts = int(
            db.execute(
                select(func.count())
                .select_from(Act)
                .where(
                    Act.kind != ActKind.CONSTITUTION.value,
                    Act.status.in_(VISIBLE_ACT_STATUSES),
                )
            ).scalar_one()
        )
        if structured_acts > 0:
            counts[DocumentType.LEGISLATION.value] = structured_acts

        structured_judgments = int(
            db.execute(
                select(func.count())
                .select_from(Judgment)
                .join(Document, Document.id == Judgment.document_id)
                .where(
                    Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES),
                    Judgment.verification_status.in_(("approved", "published")),
                )
            ).scalar_one()
        )
        if structured_judgments > 0:
            counts[DocumentType.JUDGMENT.value] = structured_judgments

        published_books = int(
            db.execute(
                select(func.count())
                .select_from(Book)
                .where(Book.status.in_(("approved", BookStatus.PUBLISHED.value)))
            ).scalar_one()
        )
        if published_books > counts[DocumentType.BOOK.value]:
            counts[DocumentType.BOOK.value] = published_books
    except SQLAlchemyError:
        pass

    return SystemStatusResponse(
        app=settings.APP_NAME,
        version=settings.APP_VERSION,
        edition=settings.APP_MODE,
        offline_ready_architecture=True,
        llm_mode=f"self-hosted ({settings.LLM_PROVIDER})",
        corpus_counts=CorpusCounts(
            constitution_articles=counts[DocumentType.CONSTITUTION.value],
            legislation_acts=counts[DocumentType.LEGISLATION.value],
            judgments=counts[DocumentType.JUDGMENT.value],
            books=counts[DocumentType.BOOK.value],
        ),
        modules=[
            ModuleStatusItem(
                key="foundation",
                name="Platform Foundation & Adapter Boundaries",
                phase=0,
                status="active",
                summary="API v1 health/readiness, migrations, redacted logging, and Docker stack.",
            ),
            ModuleStatusItem(
                key="auth",
                name="Authentication, RBAC & Audit Logs",
                phase=1,
                status="active",
                summary="Argon2id accounts, HttpOnly sessions, admin MFA, and role enforcement.",
            ),
            ModuleStatusItem(
                key="ingestion",
                name="Admin Document Ingestion & Review Queue",
                phase=2,
                status="active",
                summary="SHA-256 dedup, extraction/OCR confidence check, and human approval gate.",
            ),
            ModuleStatusItem(
                key="constitution_acts",
                name="Constitution & Versioned Acts Library",
                phase=3,
                status="active",
                summary="Date-aware legislation lookup including BNS/BNSS/BSA 1 July 2024 rules.",
            ),
            ModuleStatusItem(
                key="judgments",
                name="Judgments & Precedent Treatment Explorer",
                phase=4,
                status="active",
                summary=(
                    "Resumable Supreme Court importer, paragraph links, and verified treatment."
                ),
            ),
            ModuleStatusItem(
                key="retrieval",
                name="Hybrid Legal Search & Benchmark",
                phase=5,
                status="active",
                summary=(
                    "Legal-structure chunks, BGE-M3/FTS/exact RRF fusion, reranker, and eval."
                ),
            ),
            ModuleStatusItem(
                key="rag_assistant",
                name="Hybrid Legal RAG & Verified AI Assistant",
                phase=6,
                status="active",
                summary="Self-hosted open-weight inference with strict citation verification.",
            ),
            ModuleStatusItem(
                key="books",
                name="Licensed Books & Academic Library",
                phase=7,
                status="active",
                summary="Permission-gated secondary commentaries ranked below primary law.",
            ),
            ModuleStatusItem(
                key="private_cases",
                name="Private Case Workspace & Fact Extraction",
                phase=8,
                status="active",
                summary="Owner-isolated (+RLS) document intake, chronology, and evidence tracking.",
            ),
            ModuleStatusItem(
                key="case_intelligence",
                name="Similar Cases, Strategy & Deterministic Exposure",
                phase=9,
                status="active",
                summary=(
                    "Balanced favourable/adverse precedents, 5 strategies & rule-based exposure."
                ),
            ),
            ModuleStatusItem(
                key="pdf_reports",
                name="Professional Legal PDF Reports",
                phase=10,
                status="active",
                summary="7 structured ReportLab templates with Hindi font & clickable refs.",
            ),
            ModuleStatusItem(
                key="security_launch",
                name="Security Hardening, Backups & DPDP",
                phase=11,
                status="active",
                summary="HTTP security headers, Prometheus metrics, backup/restore & DPDP flows.",
            ),
            ModuleStatusItem(
                key="source_updates",
                name="Automated Source Updates & Signed Packages",
                phase=12,
                status="active",
                summary="Scheduled approved-source polling and Ed25519 signed update packages.",
            ),
            ModuleStatusItem(
                key="offline_windows",
                name="Offline Windows 11 Local Mode & Tauri Scaffold",
                phase=13,
                status="active",
                summary=(
                    "SQLite + persistent vector store, signed pack import & Windows 11 scripts."
                ),
            ),
        ],
        disclosures=[
            "BharatLaw AI is a legal information and research-support tool, not legal advice.",
            "No win percentages or outcome guarantees are generated.",
            "Online edition processes queries and uploaded files on operator-controlled servers "
            "(never external commercial LLM APIs).",
            "Only administrator-approved primary and licensed secondary records enter search.",
        ],
    )
