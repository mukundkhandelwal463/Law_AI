"""Verify and import Ed25519-signed offline knowledge packages into local SQLite + vectors."""

import io
import json
import uuid
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import EmbeddingProvider, ObjectStorage, VectorStore
from app.core.errors import AppError
from app.ingestion.models import Document, DocumentStatus, Source, SourceKind
from app.rag.models import Chunk, IndexStatus
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION
from app.updates.packages import verify_signed_package_bytes


@dataclass(frozen=True)
class OfflineImportSummary:
    """Counts returned after verified offline package ingestion."""

    package_id: str
    imported_documents: int
    skipped_documents: int
    imported_chunks: int
    verified_documents: int


def _parse_iso_date(raw: object) -> date | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        return date.fromisoformat(raw[:10])
    except ValueError:
        return None


def _parse_iso_datetime(raw: object) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    try:
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    except ValueError:
        return None


async def import_signed_package_offline(
    db: Session,
    *,
    bundle_bytes: bytes,
    expected_bundle_sha256: str,
    expected_public_key_b64: str,
    storage: ObjectStorage,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    actor_id: uuid.UUID | None = None,
    request_id: str = "offline-import",
) -> OfflineImportSummary:
    """Verify Ed25519 signature + SHA-256 hashes before importing approved corpus offline."""
    verification = verify_signed_package_bytes(
        bundle_bytes,
        expected_bundle_sha256=expected_bundle_sha256.strip().lower(),
        expected_public_key_b64=expected_public_key_b64.strip(),
    )
    if not verification.valid:
        raise AppError(
            code="invalid_signed_package",
            message="Signed package verification failed: " + "; ".join(verification.errors),
            status_code=400,
        )

    source = db.execute(
        select(Source).where(Source.name == "Signed Offline Knowledge Package")
    ).scalar_one_or_none()
    if source is None:
        source = Source(
            name="Signed Offline Knowledge Package",
            source_kind=SourceKind.OFFICIAL.value,
            base_url="https://offline-package.bharatlaw.local",
            licence="Verified Signed BharatLaw Update Package",
            requires_permission_record=False,
            is_active=True,
        )
        db.add(source)
        db.flush()

    now_ts = datetime.now(UTC)
    imported_docs = 0
    skipped_docs = 0
    imported_doc_id_map: dict[str, uuid.UUID] = {}

    with zipfile.ZipFile(io.BytesIO(bundle_bytes), mode="r") as zf:
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        pkg_id = str(manifest.get("package_id", "offline-pkg"))

        for entry in manifest.get("documents", []):
            orig_doc_id = str(entry["id"])
            digest = str(entry["sha256"])
            existing = db.execute(
                select(Document).where(Document.sha256 == digest)
            ).scalar_one_or_none()
            if existing is not None:
                skipped_docs += 1
                imported_doc_id_map[orig_doc_id] = existing.id
                continue

            raw_bytes = zf.read(str(entry["archive_path"]))
            file_key = f"offline_packages/{pkg_id}/{digest[:16]}.bin"
            storage.put_bytes(file_key, raw_bytes, "application/octet-stream")
            extracted_text = raw_bytes.decode("utf-8", errors="ignore")

            new_doc = Document(
                source_id=source.id,
                uploaded_by_id=actor_id,
                doc_type=str(entry["doc_type"]),
                authority_level=str(entry["authority_level"]),
                title=str(entry["title"])[:490],
                language="en",
                original_filename=f"{digest[:12]}.bin",
                mime_type="text/plain",
                file_size_bytes=len(raw_bytes),
                file_key=file_key,
                sha256=digest,
                source_url=entry.get("source_url"),
                retrieved_at=now_ts,
                published_at=_parse_iso_datetime(entry.get("published_at")) or now_ts,
                status=DocumentStatus.PUBLISHED.value,
                extracted_text=extracted_text,
                metadata_json={"imported_from_package_id": pkg_id, "signature_verified": True},
            )
            db.add(new_doc)
            db.flush()
            imported_doc_id_map[orig_doc_id] = new_doc.id
            imported_docs += 1

        chunks_raw = zf.read("chunks.jsonl").decode("utf-8").strip()
        chunk_rows: list[Chunk] = []
        model_label = getattr(embedder, "model_name", "local-offline-embedder")
        if chunks_raw:
            for line in chunks_raw.splitlines():
                ch_data = json.loads(line)
                target_doc_id = imported_doc_id_map.get(str(ch_data["document_id"]))
                if target_doc_id is None:
                    continue
                exists_chunk = db.execute(
                    select(Chunk.id).where(
                        Chunk.document_id == target_doc_id,
                        Chunk.ordinal == int(ch_data["ordinal"]),
                    )
                ).scalar_one_or_none()
                if exists_chunk is not None:
                    continue
                text_val = str(ch_data["text"])
                ch_row = Chunk(
                    id=uuid.uuid4(),
                    document_id=target_doc_id,
                    ordinal=int(ch_data["ordinal"]),
                    source_type=str(ch_data["source_type"]),
                    authority_level=str(ch_data["authority_level"]),
                    heading_path=str(ch_data["heading_path"])[:490],
                    provision_number=ch_data.get("provision_number"),
                    effective_from=_parse_iso_date(ch_data.get("effective_from")),
                    effective_to=_parse_iso_date(ch_data.get("effective_to")),
                    text=text_val,
                    token_count=max(1, len(text_val.split())),
                    embedding_model=model_label,
                    index_status=IndexStatus.INDEXED.value,
                )
                db.add(ch_row)
                chunk_rows.append(ch_row)

        db.flush()

        if chunk_rows:
            vectors = await embedder.embed_texts([c.text for c in chunk_rows])
            payloads = [
                {
                    "chunk_id": str(c.id),
                    "document_id": str(c.document_id),
                    "source_type": c.source_type,
                    "authority_level": c.authority_level,
                    "effective_from": c.effective_from.isoformat() if c.effective_from else None,
                    "effective_to": c.effective_to.isoformat() if c.effective_to else None,
                    "index_status": IndexStatus.INDEXED.value,
                }
                for c in chunk_rows
            ]
            await vector_store.upsert_vectors(
                DEFAULT_VECTOR_COLLECTION,
                [str(c.id) for c in chunk_rows],
                vectors,
                payloads,
            )

    record_audit_log(
        db,
        actor_id=actor_id,
        action="offline.package_imported",
        entity="source",
        entity_id=str(source.id),
        after={
            "package_id": pkg_id,
            "imported_documents": imported_docs,
            "skipped_documents": skipped_docs,
            "imported_chunks": len(chunk_rows),
        },
        request_id=request_id,
    )
    db.commit()
    return OfflineImportSummary(
        package_id=pkg_id,
        imported_documents=imported_docs,
        skipped_documents=skipped_docs,
        imported_chunks=len(chunk_rows),
        verified_documents=verification.verified_documents,
    )
