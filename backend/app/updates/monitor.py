"""Approved official-source update connectors staging discoveries strictly into in_review."""

import hashlib
import ipaddress
import logging
import re
import time
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from urllib.parse import urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.core.adapters import ObjectStorage
from app.core.config import Settings
from app.ingestion.models import (
    Document,
    DocumentStatus,
    DocumentType,
    IngestionJob,
    JobStatus,
    Source,
    compute_authority_level,
)
from app.updates.models import UpdateRun, UpdateRunStatus, UpdateTriggerMode

_logger = logging.getLogger(__name__)
_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


@dataclass(frozen=True)
class DiscoveredUpdateItem:
    """Single document discovered from an approved source manifest."""

    title: str
    doc_type: DocumentType
    source_url: str
    filename: str
    mime_type: str
    content_bytes: bytes
    language: str = "en"


class SourceUpdateFeed(Protocol):
    """Pluggable connector contract for approved legal source polling."""

    def fetch_updates(self, source: Source) -> list[DiscoveredUpdateItem]:
        """Fetch newly available records without bypassing authentication or rate limits."""


class StaticSourceUpdateFeed:
    """Deterministic feed adapter for staged admin payloads and tests."""

    def __init__(self, items: list[DiscoveredUpdateItem]) -> None:
        self._items = items

    def fetch_updates(self, source: Source) -> list[DiscoveredUpdateItem]:
        return list(self._items)


def validate_official_https_url(url: str) -> str:
    """Allow only public HTTPS endpoints to prevent SSRF during automated polling."""
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Automated source polling permits HTTPS URLs only.")
    host = parsed.hostname.lower()
    if host in ("localhost", "127.0.0.1", "::1") or host.endswith(".local"):
        raise ValueError("Localhost endpoints are blocked for automated external polling.")
    try:
        ip_obj = ipaddress.ip_address(host)
    except ValueError:
        return url.strip()
    if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
        raise ValueError("Private or reserved IP addresses are blocked for external polling.")
    return url.strip()


class HttpsManifestSourceFeed:
    """Polls an approved HTTPS JSON manifest respecting rate-limit delay and size caps."""

    def __init__(self, settings: Settings, timeout_seconds: float = 15.0) -> None:
        self._settings = settings
        self._timeout = timeout_seconds

    def fetch_updates(self, source: Source) -> list[DiscoveredUpdateItem]:
        manifest_url = validate_official_https_url(source.base_url)
        delay = max(0.0, self._settings.SOURCE_UPDATE_RATE_LIMIT_DELAY_SECONDS)
        if delay:
            time.sleep(delay)

        with httpx.Client(timeout=self._timeout, follow_redirects=False) as client:
            resp = client.get(manifest_url)
            resp.raise_for_status()
            payload = resp.json()

        raw_items = payload.get("items", []) if isinstance(payload, dict) else []
        results: list[DiscoveredUpdateItem] = []
        for entry in raw_items:
            if not isinstance(entry, dict):
                continue
            item_url = validate_official_https_url(str(entry["url"]))
            if delay:
                time.sleep(delay)
            with httpx.Client(timeout=self._timeout, follow_redirects=False) as client:
                doc_resp = client.get(item_url)
                doc_resp.raise_for_status()
                raw_bytes = doc_resp.content
            if len(raw_bytes) > self._settings.MAX_INGESTION_FILE_BYTES:
                _logger.warning("Skipping oversized update item from %s", source.name)
                continue
            results.append(
                DiscoveredUpdateItem(
                    title=str(entry.get("title", "Untitled Official Update"))[:490],
                    doc_type=DocumentType(str(entry.get("doc_type", DocumentType.NOTIFICATION))),
                    source_url=item_url,
                    filename=str(entry.get("filename", "update.txt"))[:200],
                    mime_type=str(entry.get("mime_type", "text/plain"))[:100],
                    content_bytes=raw_bytes,
                    language=str(entry.get("language", "en"))[:16],
                )
            )
        return results


def _sanitize_filename(filename: str) -> str:
    base = filename.replace("\\", "/").split("/")[-1]
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return (cleaned or "update.bin")[:120]


def stage_source_updates(
    db: Session,
    *,
    source: Source,
    feed: SourceUpdateFeed,
    storage: ObjectStorage,
    triggered_by_id: uuid.UUID | None = None,
    trigger_mode: UpdateTriggerMode = UpdateTriggerMode.MANUAL,
    request_id: str = "source-update",
) -> UpdateRun:
    """Poll one approved source and stage discoveries STRICTLY into DocumentStatus.IN_REVIEW."""
    started = datetime.now(UTC)
    run = UpdateRun(
        source_id=source.id,
        triggered_by_id=triggered_by_id,
        trigger_mode=trigger_mode.value,
        status=UpdateRunStatus.RUNNING.value,
        started_at=started,
    )
    db.add(run)
    db.flush()

    staged_ids: list[str] = []
    skipped = 0
    failed = 0
    discovered = 0

    try:
        items = feed.fetch_updates(source)
        discovered = len(items)
        now_ts = datetime.now(UTC)

        for item in items:
            try:
                digest = hashlib.sha256(item.content_bytes).hexdigest()
                existing = db.execute(
                    select(Document.id).where(Document.sha256 == digest)
                ).scalar_one_or_none()
                if existing is not None:
                    skipped += 1
                    continue

                safe_name = _sanitize_filename(item.filename)
                file_key = f"staging/updates/{source.id}/{digest[:16]}_{safe_name}"
                storage.put_bytes(file_key, item.content_bytes, item.mime_type)

                extracted_preview: str | None = None
                if item.mime_type.startswith("text/"):
                    extracted_preview = item.content_bytes.decode("utf-8", errors="replace")

                doc = Document(
                    source_id=source.id,
                    uploaded_by_id=triggered_by_id,
                    doc_type=item.doc_type.value,
                    authority_level=compute_authority_level(item.doc_type).value,
                    title=item.title.strip()[:490],
                    language=item.language,
                    original_filename=safe_name,
                    mime_type=item.mime_type,
                    file_size_bytes=len(item.content_bytes),
                    file_key=file_key,
                    sha256=digest,
                    source_url=item.source_url,
                    retrieved_at=now_ts,
                    status=DocumentStatus.IN_REVIEW.value,
                    extracted_text=extracted_preview,
                    metadata_json={
                        "update_run_id": str(run.id),
                        "auto_staged_review_required": True,
                    },
                )
                db.add(doc)
                db.flush()

                db.add(
                    IngestionJob(
                        document_id=doc.id,
                        stage="source_update_staging",
                        status=JobStatus.COMPLETED.value,
                        started_at=now_ts,
                        finished_at=now_ts,
                    )
                )
                staged_ids.append(str(doc.id))
            except Exception as exc:
                _logger.warning("Failed to stage discovered item: %s", type(exc).__name__)
                failed += 1

        source.last_checked = now_ts
        run.discovered_count = discovered
        run.staged_count = len(staged_ids)
        run.skipped_count = skipped
        run.failed_count = failed
        run.status = UpdateRunStatus.COMPLETED.value
        run.completed_at = now_ts
        run.summary_json = {
            "source_name": source.name,
            "staged_document_ids": staged_ids,
            "review_gate_status": DocumentStatus.IN_REVIEW.value,
        }

        record_audit_log(
            db,
            actor_id=triggered_by_id,
            action="updates.source_staged_in_review",
            entity="update_run",
            entity_id=str(run.id),
            after={
                "source_id": str(source.id),
                "discovered": discovered,
                "staged_in_review": len(staged_ids),
                "skipped": skipped,
                "failed": failed,
            },
            request_id=request_id,
        )
        db.commit()
        db.refresh(run)
        return run
    except Exception as exc:
        run.status = UpdateRunStatus.FAILED.value
        run.error_message = f"{type(exc).__name__}: {str(exc)[:300]}"
        run.completed_at = datetime.now(UTC)
        db.commit()
        db.refresh(run)
        return run
