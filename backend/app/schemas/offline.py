"""Pydantic schemas for Windows 11 offline mode diagnostics and signed package import."""

from pydantic import BaseModel


class OfflineStatusResponse(BaseModel):
    """Honest local runtime capability report."""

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


class OfflineImportResponse(BaseModel):
    """Counts returned after verified Ed25519 offline package ingestion."""

    package_id: str
    imported_documents: int
    skipped_documents: int
    imported_chunks: int
    verified_documents: int
