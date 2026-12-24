"""Standalone Windows desktop sidecar launcher for BharatLaw AI (Tauri 2 + PyInstaller).

Runs strictly on loopback 127.0.0.1:18421 (dedicated desktop port so it never collides with
dev servers on 8000), stores ALL user accounts, chats, uploaded case PDFs, and local RAG
library data under %LOCALAPPDATA%\\BharatLawAI\\data, generates a unique per-laptop
SECRET_KEY on first launch, and serves the bundled React SPA same-origin so session/CSRF cookies
work identically inside the native WebView2 desktop window.
"""

from __future__ import annotations

import os
import secrets
import sys
import tempfile
import traceback
from pathlib import Path

DEFAULT_DESKTOP_PORT = 18421


def _resolve_bundle_dir() -> Path:
    """Return PyInstaller _MEIPASS directory when frozen, else repository root."""
    frozen_base = getattr(sys, "_MEIPASS", None)
    if frozen_base:
        return Path(str(frozen_base))
    return Path(__file__).resolve().parents[1]


def _bootstrap_local_env(*, override_data_dir: Path | None = None) -> Path:
    if override_data_dir is not None:
        root_dir = override_data_dir
    else:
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

    port = int(os.environ.get("BHARATLAW_DESKTOP_PORT", str(DEFAULT_DESKTOP_PORT)))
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
        f"http://127.0.0.1:{port},http://localhost:{port},http://tauri.localhost,https://tauri.localhost",
    )
    if static_dir.exists():
        os.environ.setdefault("DESKTOP_STATIC_DIR", str(static_dir))

    return root_dir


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


def _run_smoke_test(result_file: Path | None = None) -> int:
    """Verify frozen PyInstaller sidecar imports FastAPI + Celery + workflows + SQLite FTS5."""
    try:
        with tempfile.TemporaryDirectory(
            prefix="bharatlaw_smoke_", ignore_cleanup_errors=True
        ) as tmp_dir:
            _bootstrap_local_env(override_data_dir=Path(tmp_dir))
            _init_database_and_fts()
            import app.main
            from app.db.session import get_engine

            paths = set(app.main.app.openapi().get("paths", {}).keys())
            required = {"/api/v1/health", "/api/v1/offline/models", "/api/v1/workflow/analyze"}
            missing = sorted(required - paths)
            get_engine().dispose()
            if missing:
                raise RuntimeError(f"Missing expected FastAPI routes: {missing}")
        if result_file is not None:
            result_file.write_text("SIDECAR_SMOKE_OK\n", encoding="utf-8")
        print("SIDECAR_SMOKE_OK")
        return 0
    except Exception:
        err = traceback.format_exc()
        if result_file is not None:
            result_file.write_text(err, encoding="utf-8")
        raise


def main() -> int:
    bundle_dir = _resolve_bundle_dir()
    backend_dir = bundle_dir / "backend"
    if backend_dir.exists() and str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    if "--smoke-test" in sys.argv:
        idx = sys.argv.index("--smoke-test")
        out_file = Path(sys.argv[idx + 1]) if idx + 1 < len(sys.argv) else None
        return _run_smoke_test(out_file)

    root_dir = _bootstrap_local_env()
    try:
        _init_database_and_fts()
        import uvicorn
        from app.main import app

        port = int(os.environ.get("BHARATLAW_DESKTOP_PORT", str(DEFAULT_DESKTOP_PORT)))
        uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
    except Exception:
        log_path = root_dir / "sidecar.log"
        log_path.write_text(traceback.format_exc(), encoding="utf-8")
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
