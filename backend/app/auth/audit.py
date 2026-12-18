"""Immutable audit log recording with automatic sensitive-field redaction."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.auth.models import AuditLog
from app.core.logging import redact_value


def record_audit_log(
    db: Session,
    *,
    actor_id: uuid.UUID | None,
    action: str,
    entity: str,
    entity_id: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    request_id: str = "unknown",
) -> AuditLog:
    """Persist a sanitized audit log entry inside the active DB transaction."""
    sanitized_before = redact_value(before) if before is not None else None
    sanitized_after = redact_value(after) if after is not None else None

    entry = AuditLog(
        actor_id=actor_id,
        action=action,
        entity=entity,
        entity_id=entity_id,
        before_json=sanitized_before if isinstance(sanitized_before, dict) else None,
        after_json=sanitized_after if isinstance(sanitized_after, dict) else None,
        request_id=request_id,
    )
    db.add(entry)
    return entry
