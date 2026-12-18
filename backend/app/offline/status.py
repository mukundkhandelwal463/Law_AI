"""Live local offline-mode diagnostics including Ollama detection & Tauri scaffold check."""

from dataclasses import dataclass
from pathlib import Path

import httpx
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document


@dataclass(frozen=True)
class OfflineStatusSnapshot:
    """Honest local runtime capability report for Windows 11 offline mode."""

    app_mode: str
    offline_ready: bool
    database_backend: str
    storage_backend: str
    vector_backend: str
    offline_data_dir: str
    llm_provider: str
    llm_base_url: str
    ollama_reachable: bool
    ollama_models: list[str]
    published_documents_count: int
    tauri_scaffold_present: bool
    desktop_binary_note: str


def probe_local_ollama(base_url: str) -> tuple[bool, list[str]]:
    """Probe local Ollama HTTP server with a short timeout; return (reachable, model_names)."""
    url = base_url.rstrip("/") + "/api/tags"
    try:
        with httpx.Client(timeout=1.2) as client:
            resp = client.get(url)
        if resp.status_code != 200:
            return False, []
        data = resp.json()
        models = [
            str(m.get("name", ""))
            for m in data.get("models", [])
            if isinstance(m, dict) and m.get("name")
        ]
        return True, models
    except httpx.HTTPError:
        return False, []


def get_offline_status_snapshot(db: Session, settings: Settings) -> OfflineStatusSnapshot:
    """Collect honest offline/local Windows readiness indicators."""
    db_backend = "sqlite" if settings.is_sqlite else "postgresql"
    vec_backend = (
        "local-persistent-json"
        if settings.APP_MODE == "offline"
        else ("qdrant" if settings.APP_ENV in ("staging", "production") else "in-memory-cosine")
    )
    ollama_ok, ollama_models = probe_local_ollama(settings.LLM_BASE_URL)

    pub_count = 0
    try:
        pub_count = int(
            db.execute(
                select(func.count(Document.id)).where(
                    Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES)
                )
            ).scalar_one()
        )
    except SQLAlchemyError:
        pub_count = 0

    repo_root = Path(__file__).resolve().parents[3]
    tauri_conf = repo_root / "desktop" / "src-tauri" / "tauri.conf.json"

    return OfflineStatusSnapshot(
        app_mode=settings.APP_MODE,
        offline_ready=(settings.is_sqlite and settings.OBJECT_STORAGE_BACKEND == "local"),
        database_backend=db_backend,
        storage_backend=settings.OBJECT_STORAGE_BACKEND,
        vector_backend=vec_backend,
        offline_data_dir=str(Path(settings.OFFLINE_DATA_DIR).resolve()),
        llm_provider=settings.LLM_PROVIDER,
        llm_base_url=settings.LLM_BASE_URL,
        ollama_reachable=ollama_ok,
        ollama_models=ollama_models,
        published_documents_count=pub_count,
        tauri_scaffold_present=tauri_conf.exists(),
        desktop_binary_note=(
            "Tauri 2 Windows 11 scaffold present under desktop/src-tauri/. "
            "Install Rust/Cargo to compile the native .exe/.msi installer; "
            "Python+React offline runner works immediately via scripts/start-offline.ps1."
        ),
    )
