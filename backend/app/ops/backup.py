"""Checksum-verified portable database & ObjectStorage backup and restore drill utilities."""

import base64
import hashlib
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import Date, DateTime, Table, Uuid, delete, select
from sqlalchemy.orm import Session

from app.core.adapters import ObjectStorage
from app.db.base import Base

_logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackupSummary:
    """Summary returned after creating or restoring a verified backup bundle."""

    bundle_dir: str
    tables_count: int
    rows_count: int
    objects_count: int
    manifest_sha256: str


def _serialize_cell(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _deserialize_cell(table: Table, col_name: str, raw: Any) -> Any:
    if raw is None:
        return None
    col = table.c[col_name]
    col_type = col.type
    if isinstance(col_type, Uuid) and isinstance(raw, str):
        return uuid.UUID(raw)
    if isinstance(col_type, DateTime) and isinstance(raw, str):
        dt = datetime.fromisoformat(raw)
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)
    if isinstance(col_type, Date) and isinstance(raw, str):
        return date.fromisoformat(raw)
    return raw


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_portable_backup(
    db: Session,
    *,
    storage: ObjectStorage,
    bundle_dir: Path,
    object_keys: list[str] | None = None,
) -> BackupSummary:
    """Export all tables in FK order and recorded ObjectStorage objects with SHA-256 manifest."""
    bundle_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = bundle_dir / "tables"
    objects_dir = bundle_dir / "objects"
    tables_dir.mkdir(parents=True, exist_ok=True)
    objects_dir.mkdir(parents=True, exist_ok=True)

    table_entries: list[dict[str, Any]] = []
    total_rows = 0

    for table in Base.metadata.sorted_tables:
        rows = db.execute(select(table)).mappings().all()
        encoded_rows = [{k: _serialize_cell(v) for k, v in row.items()} for row in rows]
        payload_bytes = json.dumps(encoded_rows, indent=2, ensure_ascii=False).encode("utf-8")
        rel_path = f"tables/{table.name}.json"
        (bundle_dir / rel_path).write_bytes(payload_bytes)
        table_entries.append(
            {
                "table": table.name,
                "file": rel_path,
                "row_count": len(encoded_rows),
                "sha256": _sha256_bytes(payload_bytes),
            }
        )
        total_rows += len(encoded_rows)

    keys_to_backup = list(object_keys or [])
    if not keys_to_backup:
        keys_to_backup = _collect_known_object_keys(db)

    object_entries: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for idx, key in enumerate(sorted(keys_to_backup)):
        if key in seen_keys or not key:
            continue
        seen_keys.add(key)
        try:
            raw_obj = storage.get_bytes(key)
        except Exception as exc:
            _logger.warning(
                "Skipping unreadable object %s during backup: %s", key, type(exc).__name__
            )
            continue
        encoded_key = base64.urlsafe_b64encode(key.encode("utf-8")).decode("ascii")
        rel_obj = f"objects/{idx:04d}_{encoded_key[:40]}.bin"
        (bundle_dir / rel_obj).write_bytes(raw_obj)
        object_entries.append(
            {
                "object_key": key,
                "file": rel_obj,
                "size_bytes": len(raw_obj),
                "sha256": _sha256_bytes(raw_obj),
            }
        )

    manifest = {
        "schema_version": "1.0",
        "created_at": datetime.now(UTC).isoformat(),
        "tables": table_entries,
        "objects": object_entries,
    }
    manifest_bytes = json.dumps(manifest, indent=2).encode("utf-8")
    (bundle_dir / "backup_manifest.json").write_bytes(manifest_bytes)

    return BackupSummary(
        bundle_dir=str(bundle_dir),
        tables_count=len(table_entries),
        rows_count=total_rows,
        objects_count=len(object_entries),
        manifest_sha256=_sha256_bytes(manifest_bytes),
    )


def _collect_known_object_keys(db: Session) -> list[str]:
    """Gather stored object keys referenced across documents, cases, books, and reports."""
    key_columns: list[tuple[str, str]] = [
        ("documents", "file_key"),
        ("case_documents", "file_key"),
        ("case_reports", "file_key"),
        ("book_licences", "proof_file_key"),
    ]
    found: list[str] = []
    tables_map = Base.metadata.tables
    for tbl_name, col_name in key_columns:
        tbl = tables_map.get(tbl_name)
        if tbl is None or col_name not in tbl.c:
            continue
        col = tbl.c[col_name]
        rows = db.execute(select(col).where(col.is_not(None))).scalars().all()
        found.extend(str(r) for r in rows if r)
    return found


def verify_backup_bundle(bundle_dir: Path) -> dict[str, Any]:
    """Verify SHA-256 integrity of every table snapshot and stored object in bundle."""
    manifest_path = bundle_dir / "backup_manifest.json"
    if not manifest_path.exists():
        raise ValueError("Missing backup_manifest.json in bundle directory")
    manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))

    for entry in manifest.get("tables", []):
        file_path = bundle_dir / str(entry["file"])
        if not file_path.exists():
            raise ValueError(f"Missing table backup file: {entry['file']}")
        actual_hash = _sha256_bytes(file_path.read_bytes())
        if actual_hash != entry["sha256"]:
            raise ValueError(f"Checksum mismatch for table snapshot {entry['table']}")

    for entry in manifest.get("objects", []):
        file_path = bundle_dir / str(entry["file"])
        if not file_path.exists():
            raise ValueError(f"Missing object backup file: {entry['file']}")
        actual_hash = _sha256_bytes(file_path.read_bytes())
        if actual_hash != entry["sha256"]:
            raise ValueError(f"Checksum mismatch for stored object {entry['object_key']}")

    return manifest


def restore_portable_backup(
    db: Session,
    *,
    storage: ObjectStorage,
    bundle_dir: Path,
    verify_only: bool = False,
) -> BackupSummary:
    """Verify integrity and restore database rows (FK-safe order) and ObjectStorage bytes."""
    manifest_bytes = (bundle_dir / "backup_manifest.json").read_bytes()
    manifest = verify_backup_bundle(bundle_dir)

    table_entries = manifest.get("tables", [])
    object_entries = manifest.get("objects", [])
    total_rows = sum(int(e.get("row_count", 0)) for e in table_entries)

    if verify_only:
        return BackupSummary(
            bundle_dir=str(bundle_dir),
            tables_count=len(table_entries),
            rows_count=total_rows,
            objects_count=len(object_entries),
            manifest_sha256=_sha256_bytes(manifest_bytes),
        )

    tables_map = Base.metadata.tables

    # Clear existing tables in reverse FK order before restoring snapshot rows cleanly
    for table in reversed(Base.metadata.sorted_tables):
        db.execute(delete(table))
    db.flush()

    for entry in table_entries:
        tbl_name = str(entry["table"])
        target_table = tables_map.get(tbl_name)
        if target_table is None:
            continue
        raw_rows: list[dict[str, Any]] = json.loads(
            (bundle_dir / str(entry["file"])).read_text(encoding="utf-8")
        )
        if not raw_rows:
            continue
        hydrated = [
            {col: _deserialize_cell(target_table, col, val) for col, val in row.items()}
            for row in raw_rows
        ]
        db.execute(target_table.insert(), hydrated)

    for obj_entry in object_entries:
        obj_bytes = (bundle_dir / str(obj_entry["file"])).read_bytes()
        storage.put_bytes(str(obj_entry["object_key"]), obj_bytes, "application/octet-stream")

    db.commit()
    return BackupSummary(
        bundle_dir=str(bundle_dir),
        tables_count=len(table_entries),
        rows_count=total_rows,
        objects_count=len(object_entries),
        manifest_sha256=_sha256_bytes(manifest_bytes),
    )
