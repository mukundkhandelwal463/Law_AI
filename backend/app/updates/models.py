"""SQLAlchemy models for pinned open-weight models, update runs & Ed25519 signed packages."""

import uuid
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin


class ModelRole(StrEnum):
    """Logical model service roles (swappable without changing domain logic)."""

    LLM_QA = "llm_qa"
    EMBEDDING = "embedding"
    RERANKER = "reranker"
    OCR = "ocr"
    ANALYSIS = "analysis"


class UpdateTriggerMode(StrEnum):
    """How a source-update check run was initiated."""

    MANUAL = "manual"
    SCHEDULED = "scheduled"


class UpdateRunStatus(StrEnum):
    """Lifecycle states of an automated official-source polling run."""

    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class PackageStatus(StrEnum):
    """Lifecycle state of a signed offline-compatible knowledge package."""

    DRAFT = "draft"
    SIGNED = "signed"
    SUPERSEDED = "superseded"
    REVOKED = "revoked"


class ModelCatalogueEntry(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Pinned open-weight model registry entry for online and offline Windows compatibility."""

    __tablename__ = "model_catalogue"

    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    model_format: Mapped[str] = mapped_column(String(32), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(64), nullable=False)
    sha256_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    licence: Mapped[str] = mapped_column(String(200), nullable=False)
    commercial_use_allowed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    context_length: Mapped[int | None] = mapped_column(Integer, nullable=True)
    supports_hindi: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    offline_compatible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, index=True)
    download_source_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class UpdateRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Audit record of a scheduled or admin-triggered approved-source poll."""

    __tablename__ = "update_runs"

    source_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sources.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    triggered_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    trigger_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UpdateTriggerMode.MANUAL.value
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=UpdateRunStatus.RUNNING.value, index=True
    )
    discovered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    staged_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    summary_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DataPackage(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Cryptographically signed knowledge bundle for future offline Windows desktop updates."""

    __tablename__ = "data_packages"

    package_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    version: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    edition_compatibility: Mapped[str] = mapped_column(
        String(64), nullable=False, default="online-v1/windows-offline-v1"
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=PackageStatus.SIGNED.value, index=True
    )
    document_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    chunk_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bundle_file_key: Mapped[str] = mapped_column(String(500), nullable=False)
    bundle_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    bundle_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    manifest_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    signature_algorithm: Mapped[str] = mapped_column(String(32), nullable=False, default="ed25519")
    signature_b64: Mapped[str] = mapped_column(Text, nullable=False)
    public_key_b64: Mapped[str] = mapped_column(String(128), nullable=False)
    manifest_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_by_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
