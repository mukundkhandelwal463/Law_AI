"""Idempotent offline/local ingestion of `data/raw/kaggle_v2/v2_chunks.jsonl` into SQLite + FTS5.

Populates `sources`, `documents` (APPROVED), `chunks` (INDEXED), optional SQLite FTS5
virtual table `chunks_fts`, and `vectors.json` for fast Hybrid RAG queries on laptops.

Usage:
    .venv\\Scripts\\python.exe backend\\scripts\\ingest_v2_corpus.py --core
    .venv\\Scripts\\python.exe backend\\scripts\\ingest_v2_corpus.py --all --skip-vectors
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.auth import models as _auth_models  # noqa: E402, F401
from app.db.base import Base  # noqa: E402
from app.ingestion.models import AuthorityLevel, Document, DocumentStatus, Source, SourceKind  # noqa: E402
from app.judgments import models as _judgments_models  # noqa: E402, F401
from app.legal import models as _legal_models  # noqa: E402, F401
from app.rag.embeddings import LocalDeterministicEmbeddingProvider  # noqa: E402
from app.rag.models import Chunk, IndexStatus  # noqa: E402
from app.rag.vector_store import DEFAULT_VECTOR_COLLECTION, InMemoryVectorStore  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

CORE_BUCKETS: frozenset[str] = frozenset(
    {
        "constitution",
        "repealed_acts",
        "notifications",
        "law_commission",
        "sc_aws",
    }
)

CORE_ACT_PATTERNS: tuple[str, ...] = (
    "bharatiya nyaya sanhita",
    "bharatiya nagarik suraksha sanhita",
    "bharatiya sakshya adhiniyam",
    "indian contract act",
    "arbitration and conciliation act",
    "transfer of property act",
    "consumer protection act",
    "negotiable instruments act",
    "companies act",
    "information technology act",
    "digital personal data protection act",
    "juvenile justice",
    "limitation act",
    "protection of children from sexual offences",
    "specific relief act",
    "criminal procedure (identification) act",
)

_SOURCE_META: dict[str, tuple[str, str, str, str]] = {
    "constitution": (
        "India Code — Constitution of India",
        SourceKind.OFFICIAL.value,
        "https://indiacode.gov.in/",
        "Government of India Public Document",
    ),
    "acts_central": (
        "India Code — Central Acts",
        SourceKind.OFFICIAL.value,
        "https://indiacode.gov.in/",
        "Government of India Public Document",
    ),
    "act_amendments": (
        "India Code — Act Amendments",
        SourceKind.OFFICIAL.value,
        "https://indiacode.gov.in/",
        "Government of India Public Document",
    ),
    "ordinances": (
        "India Code — Central Ordinances",
        SourceKind.OFFICIAL.value,
        "https://indiacode.gov.in/",
        "Government of India Public Document",
    ),
    "repealed_acts": (
        "India Code — Repealed Acts (Historical)",
        SourceKind.OFFICIAL.value,
        "https://indiacode.gov.in/",
        "Government of India Public Document (Repealed w.e.f. 2024-07-01)",
    ),
    "notifications": (
        "India Code — Notifications",
        SourceKind.OFFICIAL.value,
        "https://indiacode.gov.in/",
        "Government of India Public Document",
    ),
    "law_commission": (
        "Law Commission of India Reports",
        SourceKind.OFFICIAL.value,
        "https://lawcommissionofindia.nic.in/",
        "Public-Domain Government Report (Secondary Analysis)",
    ),
    "sc_aws": (
        "AWS Open Data — Indian Supreme Court Judgments",
        SourceKind.OPEN_ARCHIVE.value,
        "https://registry.opendata.aws/indian-supreme-court-judgments/",
        "CC BY 4.0 (Dattam Labs — verify against official e-SCR PDFs)",
    ),
    "hc_aws": (
        "AWS Open Data — Indian High Court Judgments",
        SourceKind.OPEN_ARCHIVE.value,
        "https://registry.opendata.aws/indian-high-court-judgments/",
        "CC BY 4.0 (Dattam Labs — verify against official HC PDFs)",
    ),
    "hf_bns": (
        "Hugging Face — BNS/BNSS/BSA Legal QA",
        SourceKind.THIRD_PARTY.value,
        "https://huggingface.co/datasets/GSMS-B/Indian-Legal-QA-BNS-BNSS-BSA",
        "Apache 2.0 (Secondary reference — always verify against India Code PDFs)",
    ),
}

_PART_RE = re.compile(r"\s*\(part\s+\d+\)\s*$", re.IGNORECASE)
_NS = uuid.UUID("72a4f50d-7a2b-4d4a-948e-b41a7a7c2e10")
_NEW_CRIMINAL_CUTOFF = date(2024, 7, 1)


def _doc_group_title(row: dict[str, object]) -> str:
    heading = str(row.get("heading") or "Untitled Legal Document").strip()
    return _PART_RE.sub("", heading).strip() or heading


def _map_source_type(bucket: str, raw_type: str) -> str:
    if bucket == "constitution":
        return "constitution"
    if bucket in ("sc_aws", "hc_aws"):
        return "judgment"
    if bucket == "notifications":
        return "notification"
    if bucket in ("law_commission", "hf_bns"):
        return "commentary"
    if raw_type in ("constitution", "legislation", "judgment", "notification", "commentary"):
        return raw_type
    return "legislation"


def _map_authority(bucket: str) -> str:
    if bucket in ("law_commission", "hf_bns"):
        return AuthorityLevel.SECONDARY.value
    return AuthorityLevel.PRIMARY.value


def _temporal_dates(bucket: str, doc_title: str) -> tuple[date | None, date | None]:
    low = doc_title.lower()
    if bucket == "repealed_acts" or any(
        old in low
        for old in (
            "indian penal code, 1860",
            "code of criminal procedure, 1973",
            "indian evidence act, 1872",
        )
    ):
        return None, _NEW_CRIMINAL_CUTOFF
    if any(
        new in low
        for new in (
            "bharatiya nyaya sanhita",
            "bharatiya nagarik suraksha sanhita",
            "bharatiya sakshya adhiniyam",
        )
    ):
        return _NEW_CRIMINAL_CUTOFF, None
    return None, None


def _extract_provision_number(heading: str, content: str) -> str | None:
    head = content[:240]
    m_art = re.search(r"(?:^|\n|\s)Article\s+(\d+[A-Z]?)\b", f"{heading}\n{head}", re.IGNORECASE)
    if m_art:
        return m_art.group(1).upper()
    m_sec = re.search(r"(?:^|\n)Section\s+(\d+[A-Z]?)\b", head, re.IGNORECASE)
    if m_sec:
        return m_sec.group(1).upper()
    m_num = re.search(r"(?:^|\n)\s*(\d+[A-Z]?)\.\s+[A-Z]", head)
    if m_num:
        return m_num.group(1).upper()
    return None


def _include_row(row: dict[str, object], mode: str) -> bool:
    if mode == "all":
        return True
    bucket = str(row.get("source_bucket") or "")
    if bucket in CORE_BUCKETS:
        return True
    if bucket == "acts_central":
        low = _doc_group_title(row).lower()
        return any(pat in low for pat in CORE_ACT_PATTERNS)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ingest v2_chunks.jsonl into BharatLaw SQLite + FTS5."
    )
    parser.add_argument(
        "--input",
        default=str(ROOT / "data" / "raw" / "kaggle_v2" / "v2_chunks.jsonl"),
        help="Path to v2_chunks.jsonl",
    )
    parser.add_argument(
        "--db-path",
        default=str(ROOT / "data" / "offline" / "bharatlaw_offline.db"),
        help="Path to target SQLite database",
    )
    parser.add_argument(
        "--vectors-path",
        default=str(ROOT / "data" / "offline" / "vectors.json"),
        help="Path to offline persistent vectors.json",
    )
    mode_grp = parser.add_mutually_exclusive_group()
    mode_grp.add_argument(
        "--core", action="store_true", help="Ingest core legal pack (~5,400 chunks)."
    )
    mode_grp.add_argument(
        "--all",
        action="store_true",
        help="Ingest all 82,436 chunks (disables vectors unless forced).",
    )
    parser.add_argument("--skip-vectors", action="store_true", help="Skip updating vectors.json.")
    parser.add_argument("--rebuild-fts", action="store_true", help="Force full FTS5 rebuild.")
    args = parser.parse_args()

    mode = "all" if args.all else "core"
    input_path = Path(args.input).resolve()
    db_path = Path(args.db_path).resolve()
    vectors_path = Path(args.vectors_path).resolve()
    if not input_path.exists():
        raise FileNotFoundError(f"Input JSONL not found: {input_path}")

    db_path.parent.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite+pysqlite:///{db_path.as_posix()}"
    engine = create_engine(db_url, future=True)
    Base.metadata.create_all(engine)
    session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    grouped: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
    total_scanned = 0
    total_selected = 0
    with input_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            total_scanned += 1
            row = json.loads(line)
            if not _include_row(row, mode):
                continue
            bucket = str(row.get("source_bucket") or "acts_central")
            grouped[(bucket, _doc_group_title(row))].append(row)
            total_selected += 1

    print(
        f"Scanned {total_scanned:,} rows -> selected {total_selected:,} chunks "
        f"across {len(grouped):,} documents ({mode} mode)."
    )

    db = session_local()
    embedder = LocalDeterministicEmbeddingProvider()
    vec_ids: list[str] = []
    vec_embs: list[list[float]] = []
    vec_payloads: list[dict[str, object]] = []
    compute_vectors = not args.skip_vectors and (mode == "core")

    now_utc = datetime.now(UTC)
    created_docs = 0
    created_chunks = 0
    skipped_chunks = 0

    try:
        # 1. Upsert Sources
        source_by_bucket: dict[str, Source] = {}
        for bucket, (name, kind, base_url, licence) in _SOURCE_META.items():
            existing_src = db.query(Source).filter(Source.name == name).one_or_none()
            if existing_src is None:
                existing_src = Source(
                    name=name,
                    source_kind=kind,
                    base_url=base_url,
                    licence=licence,
                    terms_note="Ingested from verified local v2_chunks.jsonl compliant archive.",
                    requires_permission_record=False,
                    last_checked=now_utc,
                    is_active=True,
                )
                db.add(existing_src)
                db.flush()
            source_by_bucket[bucket] = existing_src

        # 2. Upsert Documents & Chunks deterministically
        existing_chunk_ids = {str(r[0]) for r in db.execute(text("SELECT id FROM chunks")).all()}
        for (bucket, doc_title), rows in grouped.items():
            src = source_by_bucket.get(bucket, source_by_bucket["acts_central"])
            doc_key = f"v2-doc:{bucket}:{doc_title}"
            doc_id = uuid.uuid5(_NS, doc_key)
            doc_sha = hashlib.sha256(doc_key.encode("utf-8")).hexdigest()
            doc_type = _map_source_type(bucket, str(rows[0].get("source_type") or ""))
            authority = _map_authority(bucket)
            eff_from, eff_to = _temporal_dates(bucket, doc_title)

            existing_doc = db.get(Document, doc_id)
            if existing_doc is None:
                existing_doc = Document(
                    id=doc_id,
                    source_id=src.id,
                    doc_type=doc_type,
                    authority_level=authority,
                    title=doc_title[:500],
                    language="en",
                    original_filename=f"{bucket}_{doc_id.hex[:8]}.jsonl",
                    mime_type="application/jsonl",
                    file_size_bytes=sum(
                        len(str(r.get("text") or "").encode("utf-8")) for r in rows
                    ),
                    file_key=f"corpus/v2/{bucket}/{doc_id.hex}.jsonl",
                    sha256=doc_sha,
                    source_url=src.base_url,
                    retrieved_at=now_utc,
                    status=DocumentStatus.APPROVED.value,
                    version=1,
                    metadata_json={
                        "source_bucket": bucket,
                        "ingested_from": "v2_chunks.jsonl",
                        "legal_domains": sorted(
                            {str(d) for r in rows for d in (r.get("legal_domains") or [])}
                        ),
                    },
                    published_at=now_utc,
                )
                db.add(existing_doc)
                db.flush()
                created_docs += 1

            for ordinal, r in enumerate(rows, start=1):
                raw_cid = str(r.get("id") or f"{doc_id.hex}-{ordinal}")
                chunk_id = uuid.uuid5(_NS, f"v2-chunk:{raw_cid}")
                if chunk_id.hex in existing_chunk_ids or str(chunk_id) in existing_chunk_ids:
                    skipped_chunks += 1
                    continue

                heading = str(r.get("heading") or doc_title).strip()[:500]
                content = str(r.get("text") or "").strip()
                if not content:
                    continue
                year_str = str(r.get("year") or "").strip()
                dec_date = (
                    date(int(year_str), 1, 1)
                    if doc_type == "judgment"
                    and year_str.isdigit()
                    and 1950 <= int(year_str) <= 2030
                    else None
                )
                court_lvl = (
                    "supreme_court"
                    if bucket == "sc_aws"
                    else ("high_court" if bucket == "hc_aws" else None)
                )
                prov_num = _extract_provision_number(heading, content)
                tok_cnt = max(1, len(content.split()))
                chunk = Chunk(
                    id=chunk_id,
                    document_id=doc_id,
                    ordinal=ordinal,
                    source_type=doc_type,
                    authority_level=authority,
                    court_level=court_lvl,
                    state=None,
                    effective_from=eff_from,
                    effective_to=eff_to,
                    decision_date=dec_date,
                    heading_path=heading,
                    provision_number=prov_num,
                    text=content,
                    token_count=tok_cnt,
                    embedding_model=embedder.model_name,
                    index_status=IndexStatus.INDEXED.value,
                )
                db.add(chunk)
                created_chunks += 1

                if compute_vectors:
                    vec_ids.append(str(chunk_id))
                    vec_embs.append(embedder.embed_single(f"{heading}\n{content[:1200]}"))
                    vec_payloads.append(
                        {
                            "document_id": str(doc_id),
                            "index_status": IndexStatus.INDEXED.value,
                            "authority_level": authority,
                            "source_type": doc_type,
                            "court_level": court_lvl,
                            "state": None,
                            "effective_from": eff_from.isoformat() if eff_from else None,
                            "effective_to": eff_to.isoformat() if eff_to else None,
                        }
                    )

            if created_chunks and created_chunks % 500 == 0:
                db.commit()

        db.commit()

        # 3. Build / refresh SQLite FTS5 index matching SQLAlchemy Uuid hex keys
        print("Rebuilding SQLite FTS5 index `chunks_fts`...")
        db.execute(text("DROP TABLE IF EXISTS chunks_fts"))
        db.execute(
            text(
                "CREATE VIRTUAL TABLE chunks_fts USING fts5("
                "chunk_id UNINDEXED, heading_path, text, tokenize='porter unicode61')"
            )
        )
        db.execute(
            text(
                "INSERT INTO chunks_fts (chunk_id, heading_path, text) "
                "SELECT id, heading_path, text FROM chunks WHERE index_status = 'indexed'"
            )
        )
        db.commit()

    finally:
        db.close()

    # 4. Persist vectors for offline cosine search (preserving any pre-existing demo vectors)
    if compute_vectors and vec_ids:
        store = InMemoryVectorStore(persist_path=vectors_path)
        import asyncio

        asyncio.run(
            store.upsert_vectors(
                collection=DEFAULT_VECTOR_COLLECTION,
                ids=vec_ids,
                vectors=vec_embs,
                payloads=vec_payloads,
            )
        )
        print(f"Persisted {len(vec_ids):,} embeddings -> {vectors_path}")

    print(
        f"DONE: created_docs={created_docs:,} created_chunks={created_chunks:,} "
        f"skipped_chunks={skipped_chunks:,} fts5=ok db={db_path}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
