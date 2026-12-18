"""Pydantic v2 schemas for admin dashboard, user governance, and audit logs."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.auth.models import UserRole, UserStatus
from app.schemas.auth import UserPublic


class AdminOverviewResponse(BaseModel):
    """Admin governance summary metrics backed by PostgreSQL/SQLite queries."""

    total_users: int
    active_users: int
    pending_verifications: int
    active_sessions: int
    audit_events_count: int
    admin_mfa_enabled_count: int


class PaginatedUsersResponse(BaseModel):
    """Paginated user listing for administrators."""

    items: list[UserPublic]
    total: int
    page: int
    page_size: int


class AdminUserUpdateRequest(BaseModel):
    """Role or account status change requested by an administrator."""

    role: UserRole | None = None
    status: UserStatus | None = None
    reason: str = Field(default="Administrative update", min_length=3, max_length=250)


class AuditLogItem(BaseModel):
    """Sanitized audit log record."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    entity: str
    entity_id: str | None
    before_json: dict[str, Any] | None
    after_json: dict[str, Any] | None
    request_id: str
    created_at: datetime


class PaginatedAuditLogsResponse(BaseModel):
    """Paginated audit log listing."""

    items: list[AuditLogItem]
    total: int
    page: int
    page_size: int
