"""Phase 13 endpoints: Offline Windows 11 diagnostics and signed package importer."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_roles
from app.auth.models import User, UserRole
from app.core.adapters import EmbeddingProvider, ObjectStorage, VectorStore
from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.ingestion.service import get_object_storage
from app.offline.importer import import_signed_package_offline
from app.offline.local_bundle import (
    build_windows_offline_bundle_zip,
    export_local_sft_jsonl,
    ingest_local_user_document,
)
from app.offline.status import get_offline_status_snapshot
from app.rag.embeddings import get_embedding_provider
from app.rag.vector_store import get_vector_store
from app.schemas.offline import OfflineImportResponse, OfflineStatusResponse

offline_router = APIRouter(prefix="/offline", tags=["offline-windows"])

IMPORT_ROLES = (UserRole.ADMIN, UserRole.SUPER_ADMIN, UserRole.REVIEWER)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _embedder_dep(settings: Annotated[Settings, Depends(get_settings)]) -> EmbeddingProvider:
    return get_embedding_provider(settings)


def _vector_dep(settings: Annotated[Settings, Depends(get_settings)]) -> VectorStore:
    return get_vector_store(settings)


@offline_router.get(
    "/status",
    response_model=OfflineStatusResponse,
    summary="Inspect local Windows 11 offline runtime readiness and Ollama availability",
)
def get_offline_status(
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> OfflineStatusResponse:
    """Return honest runtime backend & local model availability without external calls."""
    snap = get_offline_status_snapshot(db, settings)
    return OfflineStatusResponse(
        app_mode=snap.app_mode,
        offline_ready=snap.offline_ready,
        database_backend=snap.database_backend,
        storage_backend=snap.storage_backend,
        vector_backend=snap.vector_backend,
        offline_data_dir=snap.offline_data_dir,
        llm_provider=snap.llm_provider,
        llm_base_url=snap.llm_base_url,
        ollama_reachable=snap.ollama_reachable,
        ollama_models=snap.ollama_models,
        published_documents_count=snap.published_documents_count,
        tauri_scaffold_present=snap.tauri_scaffold_present,
        desktop_binary_note=snap.desktop_binary_note,
    )


@offline_router.post(
    "/packages/import",
    response_model=OfflineImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Verify Ed25519 signature + SHA-256 and import signed knowledge package offline",
)
async def post_import_offline_package(
    request: Request,
    file: Annotated[UploadFile, File(...)],
    expected_bundle_sha256: Annotated[str, Form(min_length=64, max_length=64)],
    expected_public_key_b64: Annotated[str, Form(min_length=16, max_length=256)],
    actor: Annotated[User, Depends(require_roles(*IMPORT_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)],
    vector_store: Annotated[VectorStore, Depends(_vector_dep)],
) -> OfflineImportResponse:
    """Import signed ZIP knowledge package locally without internet access."""
    bundle_bytes = await file.read()
    summary = await import_signed_package_offline(
        db,
        bundle_bytes=bundle_bytes,
        expected_bundle_sha256=expected_bundle_sha256,
        expected_public_key_b64=expected_public_key_b64,
        storage=storage,
        embedder=embedder,
        vector_store=vector_store,
        actor_id=actor.id,
        request_id=_request_id(request),
    )
    return OfflineImportResponse(
        package_id=summary.package_id,
        imported_documents=summary.imported_documents,
        skipped_documents=summary.skipped_documents,
        imported_chunks=summary.imported_chunks,
        verified_documents=summary.verified_documents,
    )


@offline_router.get(
    "/installer/bundle",
    summary="Download real Windows 11 local offline setup bundle (.zip)",
)
def get_windows_offline_bundle() -> Response:
    """Stream BharatLaw-AI-Windows-Setup.zip containing setup script, launcher, and RAG guide."""
    zip_bytes = build_windows_offline_bundle_zip()
    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": 'attachment; filename="BharatLaw-AI-Windows-Setup.zip"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )


@offline_router.post(
    "/corpus/upload",
    status_code=status.HTTP_201_CREATED,
    summary="Add a judgment, Act, report, or licensed book directly to the local RAG index",
)
async def post_local_corpus_upload(
    file: Annotated[UploadFile, File(...)],
    title: Annotated[str, Form(min_length=2, max_length=300)],
    doc_type: Annotated[str, Form()] = "judgment",
    source_url: Annotated[str | None, Form()] = None,
    licence_confirmed: Annotated[bool, Form()] = False,
    current_user: Annotated[User, Depends(get_current_user)] = None,  # type: ignore[assignment]
    db: Annotated[Session, Depends(get_db)] = None,  # type: ignore[assignment]
    embedder: Annotated[EmbeddingProvider, Depends(_embedder_dep)] = None,  # type: ignore[assignment]
    vector_store: Annotated[VectorStore, Depends(_vector_dep)] = None,  # type: ignore[assignment]
) -> dict[str, object]:
    """Extract, chunk, and index user-added local PDFs/TXT into SQLite FTS5 + vectors."""
    file_bytes = await file.read()
    return await ingest_local_user_document(
        db,
        file_bytes=file_bytes,
        filename=file.filename or "uploaded.pdf",
        title=title,
        doc_type_raw=doc_type,
        source_url=source_url,
        licence_confirmed=licence_confirmed,
        embedder=embedder,
        vector_store=vector_store,
        owner_id=current_user.id,
    )


@offline_router.get(
    "/corpus/export-sft",
    summary="Export approved local library chunks as SFT JSONL for custom fine-tuning",
)
def get_local_sft_export(
    _current_user: Annotated[User, Depends(get_current_user)],
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    max_rows: int = Query(default=500, ge=10, le=5000),
) -> Response:
    """Download approved library JSONL (never private user cases) for custom fine-tuning."""
    payload = export_local_sft_jsonl(db, max_rows=max_rows, settings=settings)
    return Response(
        content=payload,
        media_type="application/x-ndjson",
        headers={
            "Content-Disposition": 'attachment; filename="bharatlaw_custom_sft.jsonl"',
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "no-store",
        },
    )
