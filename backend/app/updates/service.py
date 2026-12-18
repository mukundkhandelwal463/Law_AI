"""Phase 12 orchestration service: scheduled Celery poll task, packages & model catalogue."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import ObjectStorage
from app.core.config import get_settings
from app.core.errors import AppError
from app.db.session import get_session_factory
from app.ingestion.models import Source, SourceKind
from app.ingestion.service import get_object_storage
from app.updates.models import DataPackage, ModelCatalogueEntry, PackageStatus, UpdateTriggerMode
from app.updates.monitor import HttpsManifestSourceFeed, stage_source_updates
from app.workers.celery_app import celery_app


@celery_app.task(name="updates.poll_approved_sources")  # type: ignore[untyped-decorator]
def poll_approved_sources_task() -> dict[str, int]:
    """Scheduled Celery beat task checking active official sources into in_review queue."""
    session = get_session_factory()()
    settings = get_settings()
    storage = get_object_storage()
    polled = 0
    staged = 0
    try:
        sources = list(
            session.execute(
                select(Source).where(
                    Source.is_active.is_(True),
                    Source.source_kind == SourceKind.OFFICIAL.value,
                )
            )
            .scalars()
            .all()
        )
        feed = HttpsManifestSourceFeed(settings=settings)
        for src in sources:
            run = stage_source_updates(
                session,
                source=src,
                feed=feed,
                storage=storage,
                triggered_by_id=None,
                trigger_mode=UpdateTriggerMode.SCHEDULED,
                request_id="celery-beat-poll",
            )
            polled += 1
            staged += run.staged_count
        return {"polled_sources": polled, "staged_in_review": staged}
    finally:
        session.close()


def revoke_data_package(
    db: Session,
    *,
    package_db_id: uuid.UUID,
    reason: str,
    actor_id: uuid.UUID,
    request_id: str = "package-revoke",
) -> DataPackage:
    """Revoke a previously signed offline package with audit record."""
    pkg = db.get(DataPackage, package_db_id)
    if pkg is None:
        raise AppError(code="package_not_found", message="Data package not found.", status_code=404)
    pkg.status = PackageStatus.REVOKED.value
    pkg.revoked_reason = reason.strip()[:500]
    record_audit_log(
        db,
        actor_id=actor_id,
        action="updates.package_revoked",
        entity="data_package",
        entity_id=str(pkg.id),
        after={"package_id": pkg.package_id, "reason": pkg.revoked_reason},
        request_id=request_id,
    )
    db.commit()
    db.refresh(pkg)
    return pkg


def get_package_bundle_bytes(
    db: Session,
    *,
    package_db_id: uuid.UUID,
    storage: ObjectStorage,
) -> tuple[DataPackage, bytes]:
    """Load signed package metadata and archive bytes from ObjectStorage."""
    pkg = db.get(DataPackage, package_db_id)
    if pkg is None:
        raise AppError(code="package_not_found", message="Data package not found.", status_code=404)
    return pkg, storage.get_bytes(pkg.bundle_file_key)


def upsert_model_catalogue_entry(
    db: Session,
    *,
    name: str,
    role: str,
    provider: str,
    model_format: str,
    version_tag: str,
    sha256_digest: str | None,
    licence: str,
    commercial_use_allowed: bool,
    context_length: int | None,
    supports_hindi: bool,
    offline_compatible: bool,
    is_active: bool,
    download_source_url: str | None,
    notes: str | None,
    actor_id: uuid.UUID,
    request_id: str = "model-catalogue",
) -> ModelCatalogueEntry:
    """Create or update a pinned open-weight model entry with audit logging."""
    existing = db.execute(
        select(ModelCatalogueEntry).where(ModelCatalogueEntry.name == name.strip())
    ).scalar_one_or_none()
    if existing is None:
        entry = ModelCatalogueEntry(
            name=name.strip(),
            role=role,
            provider=provider,
            model_format=model_format,
            version_tag=version_tag.strip(),
            sha256_digest=sha256_digest.strip() if sha256_digest else None,
            licence=licence.strip(),
            commercial_use_allowed=commercial_use_allowed,
            context_length=context_length,
            supports_hindi=supports_hindi,
            offline_compatible=offline_compatible,
            is_active=is_active,
            download_source_url=download_source_url,
            notes=notes,
        )
        db.add(entry)
    else:
        entry = existing
        entry.role = role
        entry.provider = provider
        entry.model_format = model_format
        entry.version_tag = version_tag.strip()
        entry.sha256_digest = sha256_digest.strip() if sha256_digest else None
        entry.licence = licence.strip()
        entry.commercial_use_allowed = commercial_use_allowed
        entry.context_length = context_length
        entry.supports_hindi = supports_hindi
        entry.offline_compatible = offline_compatible
        entry.is_active = is_active
        entry.download_source_url = download_source_url
        entry.notes = notes

    db.flush()
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.model_catalogue_upserted",
        entity="model_catalogue",
        entity_id=str(entry.id),
        after={"name": entry.name, "role": entry.role, "version_tag": entry.version_tag},
        request_id=request_id,
    )
    db.commit()
    db.refresh(entry)
    return entry
