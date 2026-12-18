"""Phase 12 endpoints: automated source updates, model catalogue & Ed25519 signed packages."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.dependencies import require_roles
from app.auth.models import User, UserRole
from app.core.adapters import ObjectStorage
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.ingestion.models import Source
from app.ingestion.service import get_object_storage
from app.schemas.updates import (
    BuildPackageRequest,
    DataPackageResponse,
    ModelCatalogueResponse,
    ModelCatalogueUpsertRequest,
    PackageVerificationResponse,
    RevokePackageRequest,
    TriggerUpdatePollRequest,
    UpdateRunResponse,
)
from app.updates.models import DataPackage, ModelCatalogueEntry, PackageStatus, UpdateRun
from app.updates.monitor import (
    DiscoveredUpdateItem,
    HttpsManifestSourceFeed,
    SourceUpdateFeed,
    StaticSourceUpdateFeed,
    stage_source_updates,
)
from app.updates.packages import build_signed_knowledge_package, verify_signed_package_bytes
from app.updates.service import (
    get_package_bundle_bytes,
    revoke_data_package,
    upsert_model_catalogue_entry,
)

updates_public_router = APIRouter(tags=["updates-and-models"])
updates_admin_router = APIRouter(prefix="/admin", tags=["admin-updates-and-models"])

ADMIN_ROLES = (UserRole.ADMIN, UserRole.SUPER_ADMIN)


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


@updates_public_router.get(
    "/updates/packages",
    response_model=list[DataPackageResponse],
    summary="List currently signed offline-compatible knowledge packages",
)
def list_signed_packages_public(
    db: Annotated[Session, Depends(get_db)],
) -> list[DataPackageResponse]:
    """Return signed (non-revoked) knowledge packages for online/offline clients."""
    rows = (
        db.execute(
            select(DataPackage)
            .where(DataPackage.status == PackageStatus.SIGNED.value)
            .order_by(DataPackage.created_at.desc())
        )
        .scalars()
        .all()
    )
    return [DataPackageResponse.model_validate(r) for r in rows]


@updates_public_router.get(
    "/updates/packages/{package_db_id}/download",
    summary="Download signed offline knowledge package ZIP bundle",
)
def download_signed_package(
    package_db_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> Response:
    """Stream signed ZIP bundle with integrity header."""
    pkg, bundle_bytes = get_package_bundle_bytes(db, package_db_id=package_db_id, storage=storage)
    if pkg.status == PackageStatus.REVOKED.value:
        raise AppError(
            code="package_revoked",
            message="This knowledge package has been revoked by administrators.",
            status_code=410,
        )
    safe_name = f"{pkg.package_id}.zip"
    return Response(
        content=bundle_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{safe_name}"',
            "X-Content-Type-Options": "nosniff",
            "X-Package-SHA256": pkg.bundle_sha256,
        },
    )


@updates_public_router.post(
    "/updates/packages/{package_db_id}/verify",
    response_model=PackageVerificationResponse,
    summary="Verify Ed25519 signature and all SHA-256 digests inside a knowledge package",
)
def verify_signed_package_endpoint(
    package_db_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> PackageVerificationResponse:
    """Cryptographically verify bundle, manifest, chunks, and every archived document payload."""
    pkg, bundle_bytes = get_package_bundle_bytes(db, package_db_id=package_db_id, storage=storage)
    res = verify_signed_package_bytes(
        bundle_bytes,
        expected_bundle_sha256=pkg.bundle_sha256,
        expected_public_key_b64=pkg.public_key_b64,
    )
    return PackageVerificationResponse(
        package_id=pkg.package_id,
        valid=res.valid,
        signature_valid=res.signature_valid,
        manifest_hash_valid=res.manifest_hash_valid,
        bundle_hash_valid=res.bundle_hash_valid,
        chunks_hash_valid=res.chunks_hash_valid,
        verified_documents=res.verified_documents,
        errors=res.errors,
    )


@updates_public_router.get(
    "/models/catalogue",
    response_model=list[ModelCatalogueResponse],
    summary="List active pinned open-weight models compatible with online/offline modes",
)
def list_active_models(
    db: Annotated[Session, Depends(get_db)],
) -> list[ModelCatalogueResponse]:
    """Return active self-hosted open-weight model specifications."""
    rows = (
        db.execute(
            select(ModelCatalogueEntry)
            .where(ModelCatalogueEntry.is_active.is_(True))
            .order_by(ModelCatalogueEntry.role.asc(), ModelCatalogueEntry.name.asc())
        )
        .scalars()
        .all()
    )
    return [ModelCatalogueResponse.model_validate(r) for r in rows]


@updates_admin_router.post(
    "/updates/poll",
    response_model=UpdateRunResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Trigger approved-source update check staging discoveries strictly into in_review",
)
def admin_trigger_source_poll(
    payload: TriggerUpdatePollRequest,
    request: Request,
    admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UpdateRunResponse:
    """Poll one active source; newly discovered items never auto-publish."""
    src = db.get(Source, payload.source_id)
    if src is None:
        raise AppError(code="source_not_found", message="Source not found.", status_code=404)
    if not src.is_active:
        raise AppError(
            code="source_inactive",
            message="Cannot poll an inactive source.",
            status_code=400,
        )

    feed: SourceUpdateFeed
    if payload.staged_items is not None:
        items = [
            DiscoveredUpdateItem(
                title=item.title,
                doc_type=item.doc_type,
                source_url=item.source_url,
                filename=item.filename,
                mime_type=item.mime_type,
                content_bytes=item.content_text.encode("utf-8"),
                language=item.language,
            )
            for item in payload.staged_items
        ]
        feed = StaticSourceUpdateFeed(items)
    else:
        feed = HttpsManifestSourceFeed(settings=settings)

    run = stage_source_updates(
        db,
        source=src,
        feed=feed,
        storage=storage,
        triggered_by_id=admin_user.id,
        request_id=_request_id(request),
    )
    return UpdateRunResponse.model_validate(run)


@updates_admin_router.get(
    "/updates/runs",
    response_model=list[UpdateRunResponse],
    summary="List historical source-update poll runs",
)
def admin_list_update_runs(
    _admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> list[UpdateRunResponse]:
    """List automated and manual approved-source update check runs."""
    rows = db.execute(select(UpdateRun).order_by(UpdateRun.started_at.desc())).scalars().all()
    return [UpdateRunResponse.model_validate(r) for r in rows]


@updates_admin_router.post(
    "/packages/build",
    response_model=DataPackageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Build and Ed25519-sign an offline-ready package from approved corpus records only",
)
def admin_build_signed_package(
    payload: BuildPackageRequest,
    request: Request,
    admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> DataPackageResponse:
    """Create signed ZIP manifest + chunks + approved documents (zero private user data)."""
    pkg = build_signed_knowledge_package(
        db,
        version=payload.version,
        edition_compatibility=payload.edition_compatibility,
        storage=storage,
        settings=settings,
        created_by_id=admin_user.id,
        package_id=payload.package_id,
        request_id=_request_id(request),
    )
    return DataPackageResponse.model_validate(pkg)


@updates_admin_router.get(
    "/packages",
    response_model=list[DataPackageResponse],
    summary="List all signed, superseded, and revoked knowledge packages",
)
def admin_list_packages(
    _admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> list[DataPackageResponse]:
    """Admin overview of all built knowledge packages."""
    rows = db.execute(select(DataPackage).order_by(DataPackage.created_at.desc())).scalars().all()
    return [DataPackageResponse.model_validate(r) for r in rows]


@updates_admin_router.post(
    "/packages/{package_db_id}/revoke",
    response_model=DataPackageResponse,
    summary="Revoke a signed knowledge package with audit trail",
)
def admin_revoke_package(
    package_db_id: uuid.UUID,
    payload: RevokePackageRequest,
    request: Request,
    admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> DataPackageResponse:
    """Mark a signed package revoked so offline clients refuse download."""
    pkg = revoke_data_package(
        db,
        package_db_id=package_db_id,
        reason=payload.reason,
        actor_id=admin_user.id,
        request_id=_request_id(request),
    )
    return DataPackageResponse.model_validate(pkg)


@updates_admin_router.post(
    "/models",
    response_model=ModelCatalogueResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register or update a pinned open-weight model in model_catalogue",
)
def admin_upsert_model(
    payload: ModelCatalogueUpsertRequest,
    request: Request,
    admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> ModelCatalogueResponse:
    """Add or update an approved open-weight LLM/embedding/reranker/OCR model spec."""
    entry = upsert_model_catalogue_entry(
        db,
        name=payload.name,
        role=payload.role.value,
        provider=payload.provider,
        model_format=payload.model_format,
        version_tag=payload.version_tag,
        sha256_digest=payload.sha256_digest,
        licence=payload.licence,
        commercial_use_allowed=payload.commercial_use_allowed,
        context_length=payload.context_length,
        supports_hindi=payload.supports_hindi,
        offline_compatible=payload.offline_compatible,
        is_active=payload.is_active,
        download_source_url=payload.download_source_url,
        notes=payload.notes,
        actor_id=admin_user.id,
        request_id=_request_id(request),
    )
    return ModelCatalogueResponse.model_validate(entry)


@updates_admin_router.get(
    "/models",
    response_model=list[ModelCatalogueResponse],
    summary="List all catalogued open-weight models including inactive entries",
)
def admin_list_models(
    _admin_user: Annotated[User, Depends(require_roles(*ADMIN_ROLES))],
    db: Annotated[Session, Depends(get_db)],
) -> list[ModelCatalogueResponse]:
    """Admin overview of all model catalogue records."""
    rows = (
        db.execute(select(ModelCatalogueEntry).order_by(ModelCatalogueEntry.name.asc()))
        .scalars()
        .all()
    )
    return [ModelCatalogueResponse.model_validate(r) for r in rows]
