"""Resumable, idempotent Supreme Court judgment importer (AWS Open Data & local archive)."""

import hashlib
import json
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import boto3
from botocore import UNSIGNED
from botocore.client import BaseClient
from botocore.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import ObjectStorage
from app.core.config import Settings
from app.ingestion.extract import extract_document_content
from app.ingestion.models import (
    AuthorityLevel,
    Document,
    DocumentStatus,
    DocumentType,
    IngestionJob,
    JobStatus,
    Source,
    SourceKind,
)
from app.ingestion.ocr import OCREngine
from app.ingestion.validation import sanitize_filename
from app.judgments.models import (
    Court,
    CourtLevel,
    ImportCheckpoint,
    Judgment,
    JudgmentParagraph,
    JudgmentRecordType,
    LegalCitation,
)
from app.judgments.parser import extract_judgment_paragraphs, extract_judgment_references

AWS_SC_SOURCE_NAME = "AWS Open Data — Indian Supreme Court Judgments"
AWS_SC_BASE_URL = "https://registry.opendata.aws/indian-supreme-court-judgments/"
AWS_SC_ATTRIBUTION = (
    "Indian Supreme Court Judgments dataset (maintained by Dattam Labs, AWS Open Data Registry, "
    "CC BY 4.0). Verify critical holdings against official SCI/e-SCR copies."
)


@dataclass(frozen=True)
class JudgmentArchiveRecord:
    """Single archive record ready for idempotent ingestion."""

    external_key: str
    year: int
    case_title: str
    case_number: str
    neutral_citation: str | None
    reported_citation: str | None
    bench: str | None
    judges: list[str]
    decision_date: date | None
    disposal: str | None
    record_type: JudgmentRecordType
    source_url: str | None
    attribution: str
    filename: str
    pdf_bytes: bytes


@dataclass(frozen=True)
class ImportSummary:
    """Outcome summary of an archive import run."""

    source_name: str
    year_filter: int | None
    processed_count: int
    skipped_count: int
    failed_count: int
    last_cursor: str | None
    checkpoint_id: uuid.UUID
    errors: list[str]


class JudgmentArchiveFeed(ABC):
    """Interface for resumable judgment dataset feeds (AWS S3 or local directory)."""

    source_name: str

    @abstractmethod
    def list_records(
        self,
        *,
        year_filter: int | None = None,
        after_cursor: str | None = None,
        limit: int = 50,
    ) -> list[JudgmentArchiveRecord]:
        """Yield records sorted deterministically by external_key."""


class LocalJudgmentArchiveFeed(JudgmentArchiveFeed):
    """Reads paired *.json metadata + *.pdf files from a local directory."""

    def __init__(
        self,
        directory: Path,
        source_name: str = AWS_SC_SOURCE_NAME,
        default_attribution: str = AWS_SC_ATTRIBUTION,
    ) -> None:
        self.directory = directory
        self.source_name = source_name
        self.default_attribution = default_attribution

    def list_records(
        self,
        *,
        year_filter: int | None = None,
        after_cursor: str | None = None,
        limit: int = 50,
    ) -> list[JudgmentArchiveRecord]:
        if not self.directory.exists():
            return []

        candidates: list[tuple[str, Path, dict[str, Any]]] = []
        for meta_path in sorted(self.directory.rglob("*.json")):
            rel_key = meta_path.relative_to(self.directory).as_posix()
            raw_meta = json.loads(meta_path.read_text(encoding="utf-8"))
            rec_year = int(raw_meta["year"])
            if year_filter is not None and rec_year != year_filter:
                continue
            ext_key = str(raw_meta.get("external_key") or rel_key)
            if after_cursor and ext_key <= after_cursor:
                continue
            candidates.append((ext_key, meta_path, raw_meta))

        candidates.sort(key=lambda item: item[0])
        records: list[JudgmentArchiveRecord] = []
        for ext_key, meta_path, raw_meta in candidates:
            pdf_rel = str(raw_meta.get("pdf_file") or meta_path.with_suffix(".pdf").name)
            pdf_path = (meta_path.parent / pdf_rel).resolve()
            if not pdf_path.is_relative_to(self.directory.resolve()) or not pdf_path.exists():
                continue

            decision_date_raw = raw_meta.get("decision_date")
            decision_dt = date.fromisoformat(str(decision_date_raw)) if decision_date_raw else None
            judges_raw = raw_meta.get("judges")
            judges_list = [str(j) for j in judges_raw] if isinstance(judges_raw, list) else []
            records.append(
                JudgmentArchiveRecord(
                    external_key=ext_key,
                    year=int(raw_meta["year"]),
                    case_title=str(raw_meta["case_title"]),
                    case_number=str(raw_meta["case_number"]),
                    neutral_citation=(
                        str(raw_meta["neutral_citation"])
                        if raw_meta.get("neutral_citation")
                        else None
                    ),
                    reported_citation=(
                        str(raw_meta["reported_citation"])
                        if raw_meta.get("reported_citation")
                        else None
                    ),
                    bench=str(raw_meta["bench"]) if raw_meta.get("bench") else None,
                    judges=judges_list,
                    decision_date=decision_dt,
                    disposal=str(raw_meta["disposal"]) if raw_meta.get("disposal") else None,
                    record_type=JudgmentRecordType(
                        str(raw_meta.get("record_type") or JudgmentRecordType.FINAL_JUDGMENT.value)
                    ),
                    source_url=(
                        str(raw_meta["source_url"])
                        if raw_meta.get("source_url")
                        else AWS_SC_BASE_URL
                    ),
                    attribution=str(raw_meta.get("attribution") or self.default_attribution),
                    filename=pdf_path.name,
                    pdf_bytes=pdf_path.read_bytes(),
                )
            )
            if len(records) >= limit:
                break

        return records


class AwsOpenDataSupremeCourtFeed(JudgmentArchiveFeed):
    """Anonymous S3 reader for AWS Open Data Indian Supreme Court Judgments (CC BY 4.0)."""

    source_name = AWS_SC_SOURCE_NAME

    def __init__(
        self,
        bucket: str = "indian-supreme-court-judgments",
        metadata_prefix: str = "metadata/json/",
        pdf_prefix: str = "data/pdf/",
        region: str = "ap-south-1",
    ) -> None:
        self.bucket = bucket
        self.metadata_prefix = metadata_prefix.rstrip("/") + "/"
        self.pdf_prefix = pdf_prefix.rstrip("/") + "/"
        self._client: BaseClient = boto3.client(
            "s3",
            region_name=region,
            config=Config(signature_version=UNSIGNED),
        )

    def list_records(
        self,
        *,
        year_filter: int | None = None,
        after_cursor: str | None = None,
        limit: int = 50,
    ) -> list[JudgmentArchiveRecord]:
        prefix = (
            f"{self.metadata_prefix}year={year_filter}/"
            if year_filter is not None
            else self.metadata_prefix
        )
        list_kwargs: dict[str, object] = {
            "Bucket": self.bucket,
            "Prefix": prefix,
            "MaxKeys": limit,
        }
        if after_cursor:
            list_kwargs["StartAfter"] = after_cursor

        response = self._client.list_objects_v2(**list_kwargs)
        contents = response.get("Contents", [])
        records: list[JudgmentArchiveRecord] = []

        for obj in contents:
            key = str(obj["Key"])
            if not key.endswith(".json"):
                continue
            meta_obj = self._client.get_object(Bucket=self.bucket, Key=key)
            raw_meta = json.loads(meta_obj["Body"].read().decode("utf-8"))
            rec_year = int(raw_meta.get("year") or year_filter or 0)
            if year_filter is not None and rec_year != year_filter:
                continue
            pdf_key = str(raw_meta.get("pdf_key") or "")
            if not pdf_key:
                continue
            pdf_obj = self._client.get_object(Bucket=self.bucket, Key=pdf_key)
            pdf_bytes = bytes(pdf_obj["Body"].read())
            decision_date_raw = raw_meta.get("decision_date")
            decision_dt = date.fromisoformat(decision_date_raw) if decision_date_raw else None

            records.append(
                JudgmentArchiveRecord(
                    external_key=key,
                    year=rec_year,
                    case_title=str(raw_meta.get("case_title") or raw_meta.get("title") or key),
                    case_number=str(raw_meta.get("case_number") or "Unknown"),
                    neutral_citation=raw_meta.get("neutral_citation"),
                    reported_citation=raw_meta.get("reported_citation"),
                    bench=raw_meta.get("bench"),
                    judges=[str(j) for j in raw_meta.get("judges", [])],
                    decision_date=decision_dt,
                    disposal=raw_meta.get("disposal"),
                    record_type=JudgmentRecordType(
                        raw_meta.get("record_type", JudgmentRecordType.FINAL_JUDGMENT.value)
                    ),
                    source_url=raw_meta.get("source_url") or AWS_SC_BASE_URL,
                    attribution=AWS_SC_ATTRIBUTION,
                    filename=Path(pdf_key).name,
                    pdf_bytes=pdf_bytes,
                )
            )
            if len(records) >= limit:
                break

        return sorted(records, key=lambda r: r.external_key)


def ensure_supreme_court_and_source(db: Session) -> tuple[Court, Source]:
    """Ensure Supreme Court of India and AWS SC archive source records exist idempotently."""
    court = db.execute(select(Court).where(Court.short_code == "SCI")).scalar_one_or_none()
    if court is None:
        court = Court(
            name="Supreme Court of India",
            short_code="SCI",
            level=CourtLevel.SUPREME_COURT.value,
            state=None,
            official_url="https://www.sci.gov.in/",
            binding_scope=(
                "Binding on all courts within the territory of India under Article 141 "
                "of the Constitution of India."
            ),
        )
        db.add(court)
        db.flush()

    source = db.execute(
        select(Source).where(Source.name == AWS_SC_SOURCE_NAME)
    ).scalar_one_or_none()
    if source is None:
        source = Source(
            name=AWS_SC_SOURCE_NAME,
            source_kind=SourceKind.OPEN_ARCHIVE.value,
            base_url=AWS_SC_BASE_URL,
            licence="CC BY 4.0 (Dattam Labs)",
            terms_note="Third-party open court archive; keep attribution and verify samples.",
            requires_permission_record=False,
        )
        db.add(source)
        db.flush()

    return court, source


def run_judgment_import(
    db: Session,
    *,
    storage: ObjectStorage,
    ocr_engine: OCREngine,
    settings: Settings,
    feed: JudgmentArchiveFeed,
    actor_id: uuid.UUID | None,
    year_filter: int | None = None,
    limit: int = 50,
    resume: bool = True,
    publish_verified: bool = True,
    request_id: str = "importer",
) -> ImportSummary:
    """Import judgments resumably and idempotently with SHA-256 and external_key dedup."""
    court, source = ensure_supreme_court_and_source(db)

    after_cursor: str | None = None
    if resume:
        prev_cp = (
            db.execute(
                select(ImportCheckpoint)
                .where(
                    ImportCheckpoint.source_name == feed.source_name,
                    ImportCheckpoint.year_filter == year_filter,
                )
                .order_by(ImportCheckpoint.created_at.desc())
            )
            .scalars()
            .first()
        )
        if prev_cp is not None:
            after_cursor = prev_cp.last_cursor

    checkpoint = ImportCheckpoint(
        source_name=feed.source_name,
        year_filter=year_filter,
        last_cursor=after_cursor,
        status="running",
    )
    db.add(checkpoint)
    db.flush()

    records = feed.list_records(year_filter=year_filter, after_cursor=after_cursor, limit=limit)
    processed = 0
    skipped = 0
    failed = 0
    errors: list[str] = []

    for rec in records:
        try:
            if not rec.pdf_bytes.lstrip().startswith(b"%PDF-"):
                raise ValueError(f"Invalid PDF header for {rec.external_key}")

            digest = hashlib.sha256(rec.pdf_bytes).hexdigest()
            existing_doc = db.execute(
                select(Document).where(Document.sha256 == digest)
            ).scalar_one_or_none()
            existing_j = db.execute(
                select(Judgment).where(Judgment.external_record_key == rec.external_key)
            ).scalar_one_or_none()

            if existing_doc is not None or existing_j is not None:
                skipped += 1
                checkpoint.skipped_count = skipped
                checkpoint.last_cursor = rec.external_key
                db.flush()
                continue

            doc_id = uuid.uuid4()
            safe_name = sanitize_filename(rec.filename)
            file_key = f"corpus/{doc_id}/{safe_name}"
            storage.put_bytes(file_key, rec.pdf_bytes, "application/pdf")

            now = datetime.now(UTC)
            extraction = extract_document_content(
                data=rec.pdf_bytes,
                mime_type="application/pdf",
                language="en",
                ocr_confidence_threshold=settings.OCR_CONFIDENCE_THRESHOLD,
                ocr_engine=ocr_engine,
            )

            can_publish = publish_verified and not extraction.needs_ocr_review
            doc_status = (
                DocumentStatus.PUBLISHED.value
                if can_publish
                else (
                    DocumentStatus.OCR_REQUIRED.value
                    if extraction.needs_ocr_review
                    else DocumentStatus.IN_REVIEW.value
                )
            )
            doc = Document(
                id=doc_id,
                source_id=source.id,
                uploaded_by_id=actor_id,
                doc_type=DocumentType.JUDGMENT.value,
                authority_level=AuthorityLevel.PRIMARY.value,
                title=rec.case_title,
                language="en",
                original_filename=safe_name,
                mime_type="application/pdf",
                file_size_bytes=len(rec.pdf_bytes),
                file_key=file_key,
                sha256=digest,
                source_url=rec.source_url,
                retrieved_at=now,
                status=doc_status,
                version=1,
                extracted_text=extraction.text,
                page_count=extraction.page_count,
                ocr_used=extraction.ocr_used,
                ocr_confidence=extraction.ocr_confidence,
                extraction_warnings=extraction.warnings,
                published_at=now if can_publish else None,
            )
            db.add(doc)
            db.flush()

            db.add(
                IngestionJob(
                    document_id=doc.id,
                    stage="completed" if can_publish else "review",
                    status=(
                        JobStatus.NEEDS_OCR.value
                        if extraction.needs_ocr_review
                        else JobStatus.COMPLETED.value
                    ),
                    started_at=now,
                    finished_at=now,
                )
            )

            refs = extract_judgment_references(extraction.text or "")
            judgment = Judgment(
                document_id=doc.id,
                court_id=court.id,
                record_type=rec.record_type.value,
                case_title=rec.case_title,
                case_number=rec.case_number,
                neutral_citation=rec.neutral_citation,
                reported_citation=rec.reported_citation,
                bench=rec.bench,
                judges=rec.judges,
                decision_date=rec.decision_date,
                disposal=rec.disposal,
                acts_referenced=refs.acts,
                sections_referenced=refs.sections,
                articles_referenced=refs.articles,
                external_record_key=rec.external_key,
                attribution=rec.attribution,
                verification_status="published" if can_publish else "in_review",
                ai_summary=None,
            )
            db.add(judgment)
            db.flush()

            for para in extract_judgment_paragraphs(extraction.text or ""):
                db.add(
                    JudgmentParagraph(
                        judgment_id=judgment.id,
                        para_number=para.para_number,
                        page_number=para.page_number,
                        text=para.text,
                    )
                )
            for cited_label in refs.citations:
                db.add(
                    LegalCitation(
                        from_document_id=doc.id,
                        cited_label=cited_label,
                    )
                )

            processed += 1
            checkpoint.processed_count = processed
            checkpoint.last_cursor = rec.external_key
            db.flush()
        except Exception as exc:
            failed += 1
            checkpoint.failed_count = failed
            err_msg = f"{rec.external_key}: {type(exc).__name__}: {exc}"
            checkpoint.last_error = err_msg
            errors.append(err_msg)

    checkpoint.status = "completed" if failed == 0 else "completed_with_errors"
    record_audit_log(
        db,
        actor_id=actor_id,
        action="admin.judgments_batch_imported",
        entity="import_checkpoint",
        entity_id=str(checkpoint.id),
        after={
            "source_name": feed.source_name,
            "year_filter": year_filter,
            "processed": processed,
            "skipped": skipped,
            "failed": failed,
        },
        request_id=request_id,
    )
    db.commit()
    return ImportSummary(
        source_name=feed.source_name,
        year_filter=year_filter,
        processed_count=processed,
        skipped_count=skipped,
        failed_count=failed,
        last_cursor=checkpoint.last_cursor,
        checkpoint_id=checkpoint.id,
        errors=errors,
    )
