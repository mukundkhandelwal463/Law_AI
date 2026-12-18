"""Pydantic schemas for automated source updates, model catalogue & Ed25519 packages."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.ingestion.models import DocumentType
from app.updates.models import ModelRole


class StagedUpdateItemInput(BaseModel):
    """Single approved-source item submitted for staged in_review ingestion."""

    title: str = Field(min_length=2, max_length=490)
    doc_type: DocumentType = DocumentType.NOTIFICATION
    source_url: str = Field(min_length=8, max_length=1000)
    filename: str = Field(default="update.txt", min_length=1, max_length=200)
    mime_type: str = Field(default="text/plain", min_length=3, max_length=100)
    content_text: str = Field(min_length=1, max_length=500_000)
    language: str = Field(default="en", min_length=2, max_length=16)


class TriggerUpdatePollRequest(BaseModel):
    """Trigger manual check of an active source into DocumentStatus.IN_REVIEW."""

    source_id: uuid.UUID
    staged_items: list[StagedUpdateItemInput] | None = None


class UpdateRunResponse(BaseModel):
    """Serialized UpdateRun audit status."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source_id: uuid.UUID
    triggered_by_id: uuid.UUID | None
    trigger_mode: str
    status: str
    discovered_count: int
    staged_count: int
    skipped_count: int
    failed_count: int
    summary_json: dict[str, Any] | None
    error_message: str | None
    started_at: datetime
    completed_at: datetime | None


class BuildPackageRequest(BaseModel):
    """Build and Ed25519-sign a new offline-compatible knowledge package."""

    version: str = Field(min_length=1, max_length=64)
    edition_compatibility: str = Field(
        default="online-v1/windows-offline-v1", min_length=2, max_length=64
    )
    package_id: str | None = Field(default=None, max_length=128)


class RevokePackageRequest(BaseModel):
    """Admin revocation reason for a signed package."""

    reason: str = Field(min_length=3, max_length=500)


class DataPackageResponse(BaseModel):
    """Serialized Ed25519-signed data package metadata (never exposes private keys)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    package_id: str
    version: str
    edition_compatibility: str
    status: str
    document_count: int
    chunk_count: int
    bundle_size_bytes: int
    bundle_sha256: str
    manifest_sha256: str
    signature_algorithm: str
    signature_b64: str
    public_key_b64: str
    published_at: datetime | None
    revoked_reason: str | None
    created_at: datetime


class PackageVerificationResponse(BaseModel):
    """Result of independent cryptographic & SHA-256 package verification."""

    package_id: str
    valid: bool
    signature_valid: bool
    manifest_hash_valid: bool
    bundle_hash_valid: bool
    chunks_hash_valid: bool
    verified_documents: int
    errors: list[str]


class ModelCatalogueUpsertRequest(BaseModel):
    """Admin registration of a pinned open-weight model."""

    name: str = Field(min_length=2, max_length=200)
    role: ModelRole
    provider: str = Field(min_length=2, max_length=32)
    model_format: str = Field(min_length=2, max_length=32)
    version_tag: str = Field(min_length=1, max_length=64)
    sha256_digest: str | None = Field(default=None, max_length=64)
    licence: str = Field(min_length=2, max_length=200)
    commercial_use_allowed: bool = True
    context_length: int | None = Field(default=None, ge=512, le=1_000_000)
    supports_hindi: bool = True
    offline_compatible: bool = True
    is_active: bool = True
    download_source_url: str | None = Field(default=None, max_length=1000)
    notes: str | None = Field(default=None, max_length=2000)


class ModelCatalogueResponse(BaseModel):
    """Serialized pinned model registry record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    role: str
    provider: str
    model_format: str
    version_tag: str
    sha256_digest: str | None
    licence: str
    commercial_use_allowed: bool
    context_length: int | None
    supports_hindi: bool
    offline_compatible: bool
    is_active: bool
    download_source_url: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
