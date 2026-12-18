"""Chunk indexing & vector synchronization gated strictly to approved/published records."""

import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import EmbeddingProvider, VectorStore
from app.core.errors import AppError
from app.ingestion.models import SEARCHABLE_DOCUMENT_STATUSES, Document
from app.rag.chunker import build_chunks_for_document
from app.rag.models import Chunk, IndexStatus
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION


async def reindex_document(
    db: Session,
    *,
    document_id: uuid.UUID,
    embedder: EmbeddingProvider,
    vector_store: VectorStore,
    actor_id: uuid.UUID | None = None,
    collection: str = DEFAULT_VECTOR_COLLECTION,
    request_id: str = "reindex",
) -> int:
    """Rebuild chunks and vectors for an approved/published document, or purge if unapproved."""
    doc = db.execute(select(Document).where(Document.id == document_id)).scalar_one_or_none()
    if doc is None:
        raise AppError(code="document_not_found", message="Document not found.", status_code=404)

    # Always purge prior chunks & vectors for this document first
    db.execute(delete(Chunk).where(Chunk.document_id == doc.id))
    await vector_store.delete_by_document(collection, str(doc.id))

    if doc.status not in SEARCHABLE_DOCUMENT_STATUSES:
        record_audit_log(
            db,
            actor_id=actor_id,
            action="admin.document_index_purged",
            entity="document",
            entity_id=str(doc.id),
            after={"status": doc.status, "chunks_indexed": 0},
            request_id=request_id,
        )
        db.commit()
        return 0

    drafts = build_chunks_for_document(db, doc)
    if not drafts:
        db.commit()
        return 0

    model_label = getattr(embedder, "model_name", "configured-embedder")
    vectors = await embedder.embed_texts([d.text for d in drafts])

    chunk_ids: list[str] = []
    payloads: list[dict[str, object]] = []
    for draft in drafts:
        chunk_id = uuid.uuid4()
        chunk = Chunk(
            id=chunk_id,
            document_id=doc.id,
            provision_version_id=draft.provision_version_id,
            judgment_id=draft.judgment_id,
            ordinal=draft.ordinal,
            source_type=draft.source_type,
            authority_level=draft.authority_level,
            court_level=draft.court_level,
            state=draft.state,
            effective_from=draft.effective_from,
            effective_to=draft.effective_to,
            decision_date=draft.decision_date,
            heading_path=draft.heading_path,
            provision_number=draft.provision_number,
            page_from=draft.page_from,
            page_to=draft.page_to,
            para_from=draft.para_from,
            para_to=draft.para_to,
            text=draft.text,
            token_count=draft.token_count,
            embedding_model=str(model_label),
            index_status=IndexStatus.INDEXED.value,
        )
        db.add(chunk)
        chunk_ids.append(str(chunk_id))
        payloads.append(
            {
                "document_id": str(doc.id),
                "source_type": draft.source_type,
                "authority_level": draft.authority_level,
                "court_level": draft.court_level,
                "state": draft.state,
                "effective_from": (
                    draft.effective_from.isoformat() if draft.effective_from else None
                ),
                "effective_to": draft.effective_to.isoformat() if draft.effective_to else None,
                "index_status": IndexStatus.INDEXED.value,
            }
        )

    await vector_store.upsert_vectors(
        collection=collection,
        ids=chunk_ids,
        vectors=vectors,
        payloads=payloads,
    )
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.document_reindexed",
        entity="document",
        entity_id=str(doc.id),
        after={"chunks_indexed": len(chunk_ids), "embedding_model": str(model_label)},
        request_id=request_id,
    )
    db.commit()
    return len(chunk_ids)
