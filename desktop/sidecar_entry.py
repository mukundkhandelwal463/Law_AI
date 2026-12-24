"""Standalone Windows desktop sidecar launcher for BharatLaw AI (Tauri 2 + PyInstaller).

Runs strictly on loopback 127.0.0.1:8000, stores ALL user accounts, chats, uploaded case PDFs,
and local RAG library data under %LOCALAPPDATA%\\BharatLawAI\\data, generates a unique per-laptop
SECRET_KEY on first launch, and serves the bundled React SPA same-origin so session/CSRF cookies
work identically inside the native WebView2 desktop window.
"""

from __future__ import annotations

import os
import secrets
import sys
from pathlib import Path


def _resolve_bundle_dir() -> Path:
    """Return PyInstaller _MEIPASS directory when frozen, else repository root."""
    frozen_base = getattr(sys, "_MEIPASS", None)
    if frozen_base:
        return Path(str(frozen_base))
    return Path(__file__).resolve().parents[1]


def _bootstrap_local_env() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    root_dir = Path(local_app_data) / "BharatLawAI"
    data_dir = root_dir / "data"
    storage_dir = data_dir / "storage"
    data_dir.mkdir(parents=True, exist_ok=True)
    storage_dir.mkdir(parents=True, exist_ok=True)

    # Unique per-laptop secret key persisted locally (never hardcoded in binary)
    secret_file = root_dir / "secret.key"
    if secret_file.exists():
        secret_key = secret_file.read_text(encoding="utf-8").strip()
    else:
        secret_key = secrets.token_hex(32)
        secret_file.write_text(secret_key, encoding="utf-8")

    db_path = (data_dir / "bharatlaw_offline.db").as_posix()
    bundle_dir = _resolve_bundle_dir()
    static_dir = bundle_dir / "frontend_dist"
    if not static_dir.exists():
        static_dir = bundle_dir / "frontend" / "dist"

    os.environ.setdefault("APP_MODE", "offline")
    os.environ.setdefault("APP_ENV", "development")
    os.environ.setdefault("SECRET_KEY", secret_key)
    os.environ.setdefault("OFFLINE_DATA_DIR", str(data_dir))
    os.environ.setdefault("DATABASE_URL", f"sqlite+pysqlite:///{db_path}")
    os.environ.setdefault("OBJECT_STORAGE_BACKEND", "local")
    os.environ.setdefault("LOCAL_STORAGE_PATH", str(storage_dir))
    os.environ.setdefault("LLM_PROVIDER", "ollama")
    os.environ.setdefault("LLM_BASE_URL", "http://127.0.0.1:11434")
    os.environ.setdefault("LLM_MODEL", "bharatlaw-legal-v2")
    os.environ.setdefault("LLM_TIMEOUT_SECONDS", "120.0")
    os.environ.setdefault("INGESTION_RUN_SYNC", "true")
    os.environ.setdefault(
        "ALLOWED_ORIGINS",
        "http://127.0.0.1:8000,http://localhost:8000,http://tauri.localhost,https://tauri.localhost",
    )
    if static_dir.exists():
        os.environ.setdefault("DESKTOP_STATIC_DIR", str(static_dir))

    return data_dir


def _init_database_and_fts() -> None:
    """Create all SQLite tables & FTS5 search virtual table on first launch."""
    import app.assistant.models
    import app.auth.models
    import app.books.models
    import app.case_intelligence.models
    import app.cases.models
    import app.ingestion.models
    import app.judgments.models
    import app.legal.models
    import app.rag.models
    import app.reports.models
    import app.updates.models  # noqa: F401
    from app.db.base import Base
    from app.db.session import get_engine
    from sqlalchemy import text

    engine = get_engine()
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
                "chunk_id UNINDEXED, heading_path, text, tokenize='porter unicode61')"
            )
        )


def main() -> int:
    bundle_dir = _resolve_bundle_dir()
    backend_dir = bundle_dir / "backend"
    if backend_dir.exists() and str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    _bootstrap_local_env()
    _init_database_and_fts()

    import uvicorn
    from app.main import app

    port = int(os.environ.get("BHARATLAW_DESKTOP_PORT", "8000"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
