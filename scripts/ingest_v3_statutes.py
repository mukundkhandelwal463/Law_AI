"""Ingest the 13 verified BharatLaw AI v3 Acts & RBI directions into local offline SQLite RAG.

Reads official files directly (full text, no 180k truncation cap) and indexes into:
  - documents & chunks tables (status=approved, authority_level=primary)
  - SQLite FTS5 (chunks_fts) if present
  - Persistent local vector store (OFFLINE_DATA_DIR)

Safe & idempotent: skips documents whose SHA-256 is already stored.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

OFFLINE_DIR = (REPO_ROOT / "data" / "offline").resolve()
DB_PATH = OFFLINE_DIR / "bharatlaw_offline.db"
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
import pypdfium2 as pdfium  # noqa: E402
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

CORPUS = REPO_ROOT / "data" / "raw" / "corpus"

# Exact curated primary targets (full clean English — never legacy 100k-capped TXTs!)
TARGETS: tuple[tuple[str, str, str, str], ...] = (
    (
        "Protection of Women from Domestic Violence Act, 2005",
        "legislation",
        "acts_central/TXT/The Protection of Women from Domestic Violence Act, 2005_bdf25728.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Hindu Marriage Act, 1955",
        "legislation",
        "acts_central/TXT/The Hindu Marriage Act, 1955_456385f8.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Hindu Adoptions and Maintenance Act, 1956",
        "legislation",
        "acts_central/TXT/The Hindu Adoptions and Maintenance Act, 1956_9c082212.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Family Courts Act, 1984",
        "legislation",
        "acts_central/TXT/The Family Courts Act, 1984_c71e4687.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Motor Vehicles Act, 1988",
        "legislation",
        "acts_central/TXT/The Motor Vehicles Act, 1988_ff69e448.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Industrial Relations Code, 2020",
        "legislation",
        "acts_central/PDFs/The Industrial Relations Code, 2020_part2_737125d3.pdf",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Industrial Disputes Act, 1947",
        "legislation",
        "v3_missing_laws/Industrial Disputes Act, 1947.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Code on Wages, 2019",
        "legislation",
        "acts_central/TXT/The Code on Wages, 2019_22b62e7b.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Indian Penal Code, 1860",
        "legislation",
        "v3_missing_laws/Indian Penal Code, 1860.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Code of Criminal Procedure, 1973",
        "legislation",
        "v3_missing_laws/Code of Criminal Procedure, 1973.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Indian Evidence Act, 1872",
        "legislation",
        "v3_missing_laws/Indian Evidence Act, 1872.txt",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Bharatiya Sakshya Adhiniyam, 2023 (Full English PDF)",
        "legislation",
        "acts_central/PDFs/The Bharatiya Sakshya Adhiniyam, 2023_part1_b8e2b54c.pdf",
        "https://www.indiacode.nic.in/",
    ),
    (
        "Information Technology Act, 2000 (Full English PDF)",
        "legislation",
        "acts_central/PDFs/The Information Technology Act, 2000_part2_8c7fab1b.pdf",
        "https://www.indiacode.nic.in/",
    ),
    (
        "RBI Limiting Liability of Customers in Unauthorised EBT (2017)",
        "notification",
        "v3_missing_laws/RBI_DBR.No.Leg.BC.78_2017_Unauthorised_EBT.txt",
        "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=11040&Mode=0",
    ),
    (
        "RBI Commercial Banks Responsible Business Conduct Third Amendment, 2026 "
        "(w.e.f. 2027-01-01)",
        "notification",
        "v3_missing_laws/RBI_13543_Reserve_Bank_of_India_(Commercial_Banks_-_Responsible_Business_Conduct)_Third_Amendment_Directions,_2026.txt",  # noqa: E501
        "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13543&Mode=0",
    ),
    (
        "RBI Digital Payments Customer Protection Directions, 2026",
        "notification",
        "v3_missing_laws/RBI_13807_Reserve_Bank_of_India_(Digital_Payments_-_Customer_Protection)_Directions,_2026.txt",
        "https://www.rbi.org.in/Scripts/NotificationUser.aspx?Id=13807&Mode=0",
    ),
)

BLOCKED = ("case5", "case6", "case7", "case8", "answer_key", "do_not_upload")


def read_full_text(path: Path) -> tuple[str, int]:
    if path.suffix.lower() == ".pdf":
        doc = pdfium.PdfDocument(str(path))
        try:
            parts = []
            for i in range(len(doc)):
                pg = doc[i]
                tp = pg.get_textpage()
                try:
                    parts.append(tp.get_text_range() or "")
                finally:
                    tp.close()
                    pg.close()
            return "\n\n".join(parts), len(parts)
        finally:
            doc.close()
    return path.read_text(encoding="utf-8", errors="ignore"), 1


def split_chunks(raw: str, size: int = 1200, overlap: int = 150) -> list[str]:
    clean = " ".join(raw.split())
    if len(clean) < 150:
        return []
    out: list[str] = []
    pos = 0
    while pos < len(clean):
        seg = clean[pos : pos + size].strip()
        if len(seg) >= 120:
            out.append(seg)
        if pos + size >= len(clean):
            break
        pos += size - overlap
    return out


async def main() -> int:
    if not DB_PATH.exists():
        print(f"ERROR: Offline DB missing at {DB_PATH}")
        return 1

    settings = get_settings()
    embedder = get_embedding_provider(settings)
    vector_store = get_vector_store(settings)
    db = get_session_factory()()
    try:
        src_name = "Official India Code & RBI (BharatLaw v3)"
        src = db.execute(select(Source).where(Source.name == src_name)).scalar_one_or_none()
        now = datetime.now(UTC)
        if src is None:
            src = Source(
                name=src_name,
                source_kind=SourceKind.OFFICIAL.value,
                base_url="https://www.indiacode.nic.in/",
                licence="Government of India / Reserve Bank of India (Public Official Texts)",
                terms_note=(
                    "Verified primary bare Acts and official RBI NotificationUser.aspx text."
                ),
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

        added_docs = added_chunks = skipped_docs = 0
        for title, doc_type_str, rel_path, src_url in TARGETS:
            fp = CORPUS / rel_path
            low_name = str(fp).lower()
            if any(b in low_name for b in BLOCKED):
                raise RuntimeError(f"Holdout guard blocked: {fp}")
            if not fp.is_file():
                print(f"[MISS] {title} -> {fp}")
                continue
            raw_bytes = fp.read_bytes()
            sha = hashlib.sha256(raw_bytes).hexdigest()
            existing = db.execute(
                select(Document).where(Document.sha256 == sha)
            ).scalar_one_or_none()
            if existing is not None:
                print(f"[SKIP] Already indexed: {title}")
                skipped_docs += 1
                continue

            full_text, pages_n = read_full_text(fp)
            parts = split_chunks(full_text)
            if not parts:
                print(f"[EMPTY] {title}")
                continue

            dt = DocumentType(doc_type_str)
            doc = Document(
                source_id=src.id,
                uploaded_by_id=None,
                doc_type=dt.value,
                authority_level=AuthorityLevel.PRIMARY.value,
                title=title,
                language="en",
                original_filename=fp.name[:200],
                mime_type="application/pdf" if fp.suffix.lower() == ".pdf" else "text/plain",
                file_size_bytes=len(raw_bytes),
                file_key=f"v3-official/{sha[:12]}-{fp.name[:60]}",
                sha256=sha,
                source_url=src_url,
                retrieved_at=now,
                status=DocumentStatus.APPROVED.value,
                version=1,
                page_count=pages_n,
                extracted_text=full_text[:50_000],
                published_at=now,
            )
            db.add(doc)
            db.flush()

            chunk_rows: list[Chunk] = []
            vec_ids: list[str] = []
            vec_texts: list[str] = []
            vec_payloads: list[dict[str, object]] = []
            for idx, seg in enumerate(parts, start=1):
                cid = uuid.uuid4()
                heading = f"{title} (part {idx})"[:500]
                row = Chunk(
                    id=cid,
                    document_id=doc.id,
                    ordinal=idx,
                    source_type=dt.value,
                    authority_level=AuthorityLevel.PRIMARY.value,
                    heading_path=heading,
                    text=seg,
                    token_count=max(1, len(seg.split())),
                    embedding_model=getattr(embedder, "model_name", "local"),
                    index_status=IndexStatus.INDEXED.value,
                )
                db.add(row)
                chunk_rows.append(row)
                vec_ids.append(str(cid))
                vec_texts.append(f"{heading}\n{seg}")
                vec_payloads.append(
                    {
                        "document_id": str(doc.id),
                        "index_status": IndexStatus.INDEXED.value,
                        "authority_level": AuthorityLevel.PRIMARY.value,
                        "source_type": dt.value,
                    }
                )
            db.commit()

            if has_fts:
                for r in chunk_rows:
                    db.execute(
                        text(
                            "INSERT INTO chunks_fts (chunk_id, heading_path, text) "
                            "VALUES (:cid, :h, :t)"
                        ),
                        {"cid": r.id.hex, "h": r.heading_path, "t": r.text},
                    )
                db.commit()

            for start in range(0, len(vec_ids), 128):
                end = start + 128
                vecs = await embedder.embed_texts(vec_texts[start:end])
                await vector_store.upsert_vectors(
                    collection=DEFAULT_VECTOR_COLLECTION,
                    ids=vec_ids[start:end],
                    vectors=vecs,
                    payloads=vec_payloads[start:end],
                )

            added_docs += 1
            added_chunks += len(chunk_rows)
            print(f"[OK] {title}: {len(chunk_rows)} chunks ({pages_n} pp)", flush=True)

        tot_docs = db.execute(text("SELECT count(*) FROM documents")).scalar_one()
        tot_chunks = db.execute(text("SELECT count(*) FROM chunks")).scalar_one()
        print(
            f"\nSummary: +{added_docs} docs (+{added_chunks} chunks), skipped={skipped_docs} "
            f"| DB totals: {tot_docs} docs, {tot_chunks} chunks"
        )
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
