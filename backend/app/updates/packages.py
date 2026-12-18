"""Ed25519-signed offline-ready knowledge package builder and cryptographic verifier."""

import base64
import hashlib
import io
import json
import logging
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import ObjectStorage
from app.core.config import Settings
from app.core.errors import AppError
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.rag.models import Chunk, IndexStatus
from app.updates.models import DataPackage, ModelCatalogueEntry, PackageStatus

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PackageVerificationResult:
    """Detailed verification result for an Ed25519-signed BharatLaw knowledge package."""

    valid: bool
    signature_valid: bool
    manifest_hash_valid: bool
    bundle_hash_valid: bool
    chunks_hash_valid: bool
    verified_documents: int
    errors: list[str]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )


def load_or_generate_signing_key(settings: Settings) -> tuple[Ed25519PrivateKey, str]:
    """Load base64 32-byte Ed25519 seed from env, or generate ephemeral dev/test keypair."""
    configured = settings.PACKAGE_SIGNING_PRIVATE_KEY_B64.strip()
    if configured:
        seed = base64.b64decode(configured)
        if len(seed) != 32:
            raise ValueError("PACKAGE_SIGNING_PRIVATE_KEY_B64 must decode to exactly 32 bytes.")
        priv = Ed25519PrivateKey.from_private_bytes(seed)
    elif settings.APP_ENV in ("staging", "production"):
        raise AppError(
            code="signing_key_missing",
            message="PACKAGE_SIGNING_PRIVATE_KEY_B64 must be configured in staging/production.",
            status_code=500,
        )
    else:
        _logger.warning("Using ephemeral Ed25519 signing key in non-production environment.")
        priv = Ed25519PrivateKey.generate()

    pub_bytes = priv.public_key().public_bytes_raw()
    return priv, base64.b64encode(pub_bytes).decode("ascii")


def build_signed_knowledge_package(
    db: Session,
    *,
    version: str,
    edition_compatibility: str,
    storage: ObjectStorage,
    settings: Settings,
    created_by_id: uuid.UUID | None = None,
    package_id: str | None = None,
    request_id: str = "package-build",
) -> DataPackage:
    """Package ONLY approved/published corpus records into an Ed25519-signed ZIP bundle.

    Strictly excludes unapproved/in_review corpus entries and ALL private user cases/chats.
    """
    priv_key, pub_key_b64 = load_or_generate_signing_key(settings)
    now_dt = datetime.now(UTC)
    final_pkg_id = package_id or (
        f"bharatlaw-kb-{now_dt.strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
    )

    docs = list(
        db.execute(
            select(Document)
            .where(Document.status.in_(SEARCHABLE_DOCUMENT_STATUSES))
            .order_by(Document.id.asc())
        )
        .scalars()
        .all()
    )

    doc_ids = [d.id for d in docs]
    chunks: list[Chunk] = []
    if doc_ids:
        chunks = list(
            db.execute(
                select(Chunk)
                .where(
                    Chunk.document_id.in_(doc_ids),
                    Chunk.index_status == IndexStatus.INDEXED.value,
                )
                .order_by(Chunk.document_id.asc(), Chunk.ordinal.asc())
            )
            .scalars()
            .all()
        )

    models = list(
        db.execute(
            select(ModelCatalogueEntry)
            .where(
                ModelCatalogueEntry.is_active.is_(True),
                ModelCatalogueEntry.offline_compatible.is_(True),
            )
            .order_by(ModelCatalogueEntry.name.asc())
        )
        .scalars()
        .all()
    )

    chunks_lines = [
        json.dumps(
            {
                "id": str(c.id),
                "document_id": str(c.document_id),
                "ordinal": c.ordinal,
                "source_type": c.source_type,
                "authority_level": c.authority_level,
                "heading_path": c.heading_path,
                "provision_number": c.provision_number,
                "effective_from": c.effective_from.isoformat() if c.effective_from else None,
                "effective_to": c.effective_to.isoformat() if c.effective_to else None,
                "text": c.text,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        for c in chunks
    ]
    chunks_bytes = ("\n".join(chunks_lines)).encode("utf-8")
    chunks_sha256 = _sha256(chunks_bytes)

    zip_buffer = io.BytesIO()
    doc_manifest_entries: list[dict[str, Any]] = []
    with zipfile.ZipFile(zip_buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("chunks.jsonl", chunks_bytes)
        for doc in docs:
            try:
                raw_bytes = storage.get_bytes(doc.file_key)
            except Exception:
                raw_bytes = (doc.extracted_text or "").encode("utf-8")
            arc_name = f"documents/{doc.id}.bin"
            zf.writestr(arc_name, raw_bytes)
            doc_manifest_entries.append(
                {
                    "id": str(doc.id),
                    "title": doc.title,
                    "doc_type": doc.doc_type,
                    "authority_level": doc.authority_level,
                    "status": doc.status,
                    "source_id": str(doc.source_id),
                    "source_url": doc.source_url,
                    "archive_path": arc_name,
                    "sha256": _sha256(raw_bytes),
                    "size_bytes": len(raw_bytes),
                    "published_at": doc.published_at.isoformat() if doc.published_at else None,
                }
            )

        manifest: dict[str, Any] = {
            "schema_version": "1.0",
            "package_id": final_pkg_id,
            "version": version,
            "edition_compatibility": edition_compatibility,
            "created_at": now_dt.isoformat(),
            "document_count": len(doc_manifest_entries),
            "chunk_count": len(chunks),
            "chunks_sha256": chunks_sha256,
            "documents": doc_manifest_entries,
            "model_catalogue_compatibility": [
                {
                    "name": m.name,
                    "role": m.role,
                    "model_format": m.model_format,
                    "version_tag": m.version_tag,
                    "sha256_digest": m.sha256_digest,
                }
                for m in models
            ],
        }
        manifest_bytes = _canonical_json_bytes(manifest)
        manifest_sha256 = _sha256(manifest_bytes)
        signature_b64 = base64.b64encode(priv_key.sign(manifest_bytes)).decode("ascii")

        sig_doc = {
            "algorithm": "ed25519",
            "manifest_sha256": manifest_sha256,
            "signature_b64": signature_b64,
            "public_key_b64": pub_key_b64,
        }
        zf.writestr("manifest.json", manifest_bytes)
        zf.writestr("signature.json", _canonical_json_bytes(sig_doc))

    bundle_bytes = zip_buffer.getvalue()
    bundle_sha256 = _sha256(bundle_bytes)
    bundle_file_key = f"packages/{final_pkg_id}.zip"
    storage.put_bytes(bundle_file_key, bundle_bytes, "application/zip")

    pkg = DataPackage(
        package_id=final_pkg_id,
        version=version,
        edition_compatibility=edition_compatibility,
        status=PackageStatus.SIGNED.value,
        document_count=len(doc_manifest_entries),
        chunk_count=len(chunks),
        bundle_file_key=bundle_file_key,
        bundle_size_bytes=len(bundle_bytes),
        bundle_sha256=bundle_sha256,
        manifest_sha256=manifest_sha256,
        signature_algorithm="ed25519",
        signature_b64=signature_b64,
        public_key_b64=pub_key_b64,
        manifest_json=manifest,
        created_by_id=created_by_id,
        published_at=now_dt,
    )
    db.add(pkg)
    db.flush()

    record_audit_log(
        db,
        actor_id=created_by_id,
        action="updates.package_signed",
        entity="data_package",
        entity_id=str(pkg.id),
        after={
            "package_id": pkg.package_id,
            "version": pkg.version,
            "document_count": pkg.document_count,
            "bundle_sha256": pkg.bundle_sha256,
        },
        request_id=request_id,
    )
    db.commit()
    db.refresh(pkg)
    return pkg


def verify_signed_package_bytes(
    bundle_bytes: bytes,
    *,
    expected_bundle_sha256: str,
    expected_public_key_b64: str,
) -> PackageVerificationResult:
    """Verify bundle SHA-256, manifest SHA-256, Ed25519 signature, chunks & all doc hashes."""
    errors: list[str] = []
    bundle_hash_valid = _sha256(bundle_bytes) == expected_bundle_sha256
    if not bundle_hash_valid:
        errors.append("ZIP bundle SHA-256 digest does not match expected package hash.")

    signature_valid = False
    manifest_hash_valid = False
    chunks_hash_valid = False
    verified_docs = 0

    try:
        with zipfile.ZipFile(io.BytesIO(bundle_bytes), mode="r") as zf:
            names = set(zf.namelist())
            for req in ("manifest.json", "signature.json", "chunks.jsonl"):
                if req not in names:
                    errors.append(f"Missing required archive entry: {req}")
            if errors and len(names.intersection({"manifest.json", "signature.json"})) < 2:
                return PackageVerificationResult(
                    valid=False,
                    signature_valid=False,
                    manifest_hash_valid=False,
                    bundle_hash_valid=bundle_hash_valid,
                    chunks_hash_valid=False,
                    verified_documents=0,
                    errors=errors,
                )

            manifest_bytes = zf.read("manifest.json")
            sig_info = json.loads(zf.read("signature.json").decode("utf-8"))
            manifest = json.loads(manifest_bytes.decode("utf-8"))

            actual_manifest_hash = _sha256(manifest_bytes)
            manifest_hash_valid = actual_manifest_hash == sig_info.get("manifest_sha256")
            if not manifest_hash_valid:
                errors.append("Manifest SHA-256 does not match signature metadata.")

            try:
                pub_raw = base64.b64decode(expected_public_key_b64)
                sig_raw = base64.b64decode(str(sig_info.get("signature_b64", "")))
                Ed25519PublicKey.from_public_bytes(pub_raw).verify(sig_raw, manifest_bytes)
                signature_valid = True
            except (InvalidSignature, ValueError):
                signature_valid = False
                errors.append("Ed25519 signature verification failed.")

            if "chunks.jsonl" in names:
                actual_chunks_hash = _sha256(zf.read("chunks.jsonl"))
                chunks_hash_valid = actual_chunks_hash == manifest.get("chunks_sha256")
                if not chunks_hash_valid:
                    errors.append("chunks.jsonl SHA-256 mismatch.")

            for doc_entry in manifest.get("documents", []):
                arc_path = str(doc_entry["archive_path"])
                if arc_path not in names:
                    errors.append(f"Missing document payload: {arc_path}")
                    continue
                actual_doc_hash = _sha256(zf.read(arc_path))
                if actual_doc_hash != doc_entry["sha256"]:
                    errors.append(f"Document SHA-256 mismatch for {arc_path}")
                    continue
                verified_docs += 1
    except (zipfile.BadZipFile, json.JSONDecodeError, KeyError) as exc:
        errors.append(f"Corrupt package archive: {type(exc).__name__}")

    valid = (
        bundle_hash_valid
        and manifest_hash_valid
        and signature_valid
        and chunks_hash_valid
        and not errors
    )
    return PackageVerificationResult(
        valid=valid,
        signature_valid=signature_valid,
        manifest_hash_valid=manifest_hash_valid,
        bundle_hash_valid=bundle_hash_valid,
        chunks_hash_valid=chunks_hash_valid,
        verified_documents=verified_docs,
        errors=errors,
    )
