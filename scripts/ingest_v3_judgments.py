"""Ingest substantive High Court judgments (25/25 courts) from v3_chunks.jsonl into SQLite RAG.

Reads only `source_type == "judgment"` rows tagged as `HC [` (Supreme Court is already in the DB).
Groups chunks by case heading into approved primary `Document` + `Chunk` rows, updates SQLite
FTS5 (`chunks_fts`) when present, and upserts into the persistent local vector store.

Safe & idempotent: skips documents whose SHA-256 already exists and refuses hold-out filenames.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import sys
import uuid
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

OFFLINE_DIR = (REPO_ROOT / "data" / "offline").resolve()
DB_PATH = OFFLINE_DIR / "bharatlaw_offline.db"
CHUNKS_PATH = REPO_ROOT / "data" / "raw" / "v3_dataset" / "v3_chunks.jsonl"

os.environ.setdefault("APP_MODE", "offline")
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("OFFLINE_DATA_DIR", str(OFFLINE_DIR))
os.environ.setdefault("DATABASE_URL", f"sqlite+pysqlite:///{DB_PATH.as_posix()}")

import app.auth.models  # noqa: E402
import app.books.models  # noqa: E402
import app.cases.models  # noqa: E402
import app.ingestion.models  # noqa: E402
import app.judgments.models  # noqa: E402
import app.legal.models  # noqa: E402
import app.rag.models  # noqa: E402, F401
from app.core.config import get_settings  # noqa: E402
from app.db.session import get_session_factory  # noqa: E402
from app.ingestion.models import (  # noqa: E402
    AuthorityLevel,
    Document,
    DocumentStatus,
    DocumentType,
    Source,
    SourceKind,
)
from app.rag.embeddings import get_embedding_provider  # noqa: E402
from app.rag.models import Chunk, IndexStatus  # noqa: E402
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION, get_vector_store  # noqa: E402
from sqlalchemy import select, text  # noqa: E402

BLOCKED = ("case5", "case6", "case7", "case8", "answer_key", "do_not_upload")


async def main() -> int:
    if not DB_PATH.exists():
        print(f"ERROR: Offline DB missing at {DB_PATH}")
        return 1
    if not CHUNKS_PATH.exists():
        print(f"ERROR: v3_chunks.jsonl missing at {CHUNKS_PATH}")
        return 1

    grouped: dict[str, list[dict[str, object]]] = defaultdict(list)
    with CHUNKS_PATH.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            if row.get("source_type") != "judgment":
                continue
            heading = str(row.get("heading") or "").strip()
            if not heading.startswith("HC ["):
                continue
            if any(b in heading.lower() for b in BLOCKED):
                continue
            txt = str(row.get("text") or "").strip()
            if len(txt) < 120:
                continue
            grouped[heading].append(row)

    print(f"Loaded {len(grouped)} unique HC judgment groups from {CHUNKS_PATH.name}")

    settings = get_settings()
    embedder = get_embedding_provider(settings)
    vector_store = get_vector_store(settings)
    db = get_session_factory()()
    try:
        src_name = "AWS Open Data — Indian High Court Judgments"
        src = db.execute(select(Source).where(Source.name == src_name)).scalar_one_or_none()
        now = datetime.now(UTC)
        if src is None:
            src = Source(
                name=src_name,
                source_kind=SourceKind.OPEN_DATASET.value,
                base_url="https://registry.opendata.aws/indian-high-court-judgments/",
                licence="CC BY 4.0 (Dattam Labs — AWS Open Data)",
                terms_note="Substantive 25/25 High Court rulings imported from v3_chunks.jsonl.",
                requires_permission_record=False,
                last_checked=now,
                is_active=True,
            )
            db.add(src)
            db.flush()

        has_fts = (
            db.execute(
                text("SELECT 1 FROM sqlite_master WHERE type='table' AND name='chunks_fts' LIMIT 1")
            ).first()
            is not None
        )

        added_docs = 0
        added_chunks = 0
        skipped_docs = 0
        pending_ids: list[str] = []
        pending_vecs: list[list[float]] = []
        pending_payloads: list[dict[str, object]] = []

        for idx, (heading, rows) in enumerate(sorted(grouped.items()), start=1):
            joined = "\n\n".join(str(r["text"]) for r in rows)
            sha = hashlib.sha256(joined.encode("utf-8")).hexdigest()
            existing = db.execute(
                select(Document.id).where(Document.sha256 == sha)
            ).scalar_one_or_none()
            if existing is not None:
                skipped_docs += 1
                continue

            # Extract court bench hint for metadata (e.g. "HC [court=7_26/bench=dhcdb]")
            bench_tag = heading.split("—")[0].strip()[:120]
            doc = Document(
                source_id=src.id,
                uploaded_by_id=None,
                title=heading[:280],
                doc_type=DocumentType.JUDGMENT.value,
                authority_level=AuthorityLevel.PRIMARY.value,
                language="en",
                original_filename=f"hc_{sha[:12]}.txt",
                mime_type="text/plain",
                file_size_bytes=len(joined.encode("utf-8")),
                file_key=f"v3-hc-open-data/{sha[:12]}.txt",
                sha256=sha,
                source_url="https://registry.opendata.aws/indian-high-court-judgments/",
                retrieved_at=now,
                status=DocumentStatus.APPROVED.value,
                version=1,
                published_at=now,
                extracted_text=joined[:50_000],
                page_count=len(rows),
            )
            db.add(doc)
            db.flush()

            texts = [str(r["text"]).strip() for r in rows]
            vectors = await embedder.embed_texts([f"{heading[:240]}\n{t}" for t in texts])

            vec_ids: list[str] = []
            vec_payloads: list[dict[str, object]] = []
            for ord_i, (txt, _vec) in enumerate(zip(texts, vectors, strict=True), start=1):
                cid = uuid.uuid4()
                chunk = Chunk(
                    id=cid,
                    document_id=doc.id,
                    ordinal=ord_i,
                    source_type=DocumentType.JUDGMENT.value,
                    authority_level=AuthorityLevel.PRIMARY.value,
                    court_level="high_court",
                    state=bench_tag[:64],
                    heading_path=heading[:240],
                    page_from=ord_i,
                    page_to=ord_i,
                    text=txt,
                    token_count=max(1, len(txt.split())),
                    embedding_model=embedder.model_name,
                    index_status=IndexStatus.INDEXED.value,
                )
                db.add(chunk)
                if has_fts:
                    db.execute(
                        text(
                            "INSERT INTO chunks_fts (chunk_id, heading_path, text) "
                            "VALUES (:cid, :hp, :tx)"
                        ),
                        {"cid": cid.hex, "hp": chunk.heading_path, "tx": txt},
                    )
                vec_ids.append(str(cid))
                vec_payloads.append(
                    {
                        "document_id": str(doc.id),
                        "index_status": IndexStatus.INDEXED.value,
                        "source_type": DocumentType.JUDGMENT.value,
                        "authority_level": AuthorityLevel.PRIMARY.value,
                        "court_level": "high_court",
                        "state": bench_tag[:64],
                    }
                )

            pending_ids.extend(vec_ids)
            pending_vecs.extend(vectors)
            pending_payloads.extend(vec_payloads)
            added_docs += 1
            added_chunks += len(texts)
            if idx % 100 == 0:
                db.commit()
                print(
                    f"  progress: {idx}/{len(grouped)} groups "
                    f"(+{added_docs} docs, +{added_chunks} chunks)"
                )

        db.commit()
        print(f"Writing {len(pending_ids)} vectors to persistent store...", flush=True)
        if pending_ids:
            await vector_store.upsert_vectors(
                collection=DEFAULT_VECTOR_COLLECTION,
                ids=pending_ids,
                vectors=pending_vecs,
                payloads=pending_payloads,
            )
        tot_docs = db.execute(text("SELECT count(*) FROM documents")).scalar_one()
        tot_chunks = db.execute(text("SELECT count(*) FROM chunks")).scalar_one()
        print(
            f"\nSummary: +{added_docs} HC docs (+{added_chunks} chunks), skipped={skipped_docs} "
            f"| DB totals: {tot_docs} docs, {tot_chunks} chunks"
        )
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
