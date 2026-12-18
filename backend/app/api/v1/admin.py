"""Server-enforced administrative routes for user governance and audit log inspection."""

import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.auth.dependencies import require_roles
from app.auth.models import AuditLog, User, UserRole, UserSession, UserStatus
from app.core.errors import AppError
from app.db.session import get_db
from app.schemas.admin import (
    AdminOverviewResponse,
    AdminUserUpdateRequest,
    AuditLogItem,
    PaginatedAuditLogsResponse,
    PaginatedUsersResponse,
)
from app.schemas.auth import UserPublic

router = APIRouter(prefix="/admin", tags=["admin"])


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    summary="Admin governance overview",
)
def admin_overview(
    _actor: Annotated[
        User,
        Depends(require_roles(UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN)),
    ],
    db: Annotated[Session, Depends(get_db)],
) -> AdminOverviewResponse:
    """Return real database-backed user, session, and audit statistics."""
    now = datetime.now(UTC)
    total_users = int(db.execute(select(func.count()).select_from(User)).scalar_one())
    active_users = int(
        db.execute(
            select(func.count()).select_from(User).where(User.status == UserStatus.ACTIVE.value)
        ).scalar_one()
    )
    pending_verifications = int(
        db.execute(
            select(func.count())
            .select_from(User)
            .where(User.status == UserStatus.PENDING_VERIFICATION.value)
        ).scalar_one()
    )
    active_sessions = int(
        db.execute(
            select(func.count())
            .select_from(UserSession)
            .where(UserSession.revoked_at.is_(None), UserSession.expires_at > now)
        ).scalar_one()
    )
    audit_events_count = int(db.execute(select(func.count()).select_from(AuditLog)).scalar_one())
    admin_mfa_enabled_count = int(
        db.execute(
            select(func.count())
            .select_from(User)
            .where(
                User.role.in_(
                    [UserRole.REVIEWER.value, UserRole.ADMIN.value, UserRole.SUPER_ADMIN.value]
                ),
                User.mfa_enabled.is_(True),
            )
        ).scalar_one()
    )

    return AdminOverviewResponse(
        total_users=total_users,
        active_users=active_users,
        pending_verifications=pending_verifications,
        active_sessions=active_sessions,
        audit_events_count=audit_events_count,
        admin_mfa_enabled_count=admin_mfa_enabled_count,
    )


@router.get(
    "/users",
    response_model=PaginatedUsersResponse,
    summary="List registered users (admin only)",
)
def list_users(
    _actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> PaginatedUsersResponse:
    """Return paginated users without credential fields."""
    total = int(db.execute(select(func.count()).select_from(User)).scalar_one())
    rows = (
        db.execute(
            select(User)
            .order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return PaginatedUsersResponse(
        items=[UserPublic.model_validate(u) for u in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch(
    "/users/{user_id}/role",
    response_model=UserPublic,
    summary="Update user role or account status",
)
def update_user_role_or_status(
    user_id: uuid.UUID,
    payload: AdminUserUpdateRequest,
    request: Request,
    actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
) -> UserPublic:
    """Update a target user's role or status with privilege escalation guards and audit logs."""
    if payload.role is None and payload.status is None:
        raise AppError(
            code="no_changes_requested",
            message="Provide a role or status update.",
            status_code=400,
        )

    target = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if target is None:
        raise AppError(code="user_not_found", message="Target user not found.", status_code=404)

    if target.id == actor.id:
        raise AppError(
            code="cannot_modify_self",
            message="Administrators cannot modify their own role or suspension status.",
            status_code=400,
        )

    if actor.role != UserRole.SUPER_ADMIN.value and (
        target.role == UserRole.SUPER_ADMIN.value or payload.role == UserRole.SUPER_ADMIN
    ):
        raise AppError(
            code="forbidden_escalation",
            message="Only super_admin may modify or assign super_admin privileges.",
            status_code=403,
        )

    before = {"role": target.role, "status": target.status}
    if payload.role is not None:
        target.role = payload.role.value
    if payload.status is not None:
        target.status = payload.status.value
        if payload.status == UserStatus.SUSPENDED:
            db.execute(
                update(UserSession)
                .where(UserSession.user_id == target.id, UserSession.revoked_at.is_(None))
                .values(revoked_at=datetime.now(UTC))
            )

    after = {"role": target.role, "status": target.status, "reason": payload.reason}
    record_audit_log(
        db,
        actor_id=actor.id,
        action="admin.user_updated",
        entity="user",
        entity_id=str(target.id),
        before=before,
        after=after,
        request_id=_request_id(request),
    )
    db.commit()
    db.refresh(target)
    return UserPublic.model_validate(target)


@router.get(
    "/audit-logs",
    response_model=PaginatedAuditLogsResponse,
    summary="Inspect audit logs (admin only)",
)
def list_audit_logs(
    _actor: Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.SUPER_ADMIN))],
    db: Annotated[Session, Depends(get_db)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PaginatedAuditLogsResponse:
    """Return newest-first paginated audit records."""
    total = int(db.execute(select(func.count()).select_from(AuditLog)).scalar_one())
    rows = (
        db.execute(
            select(AuditLog)
            .order_by(AuditLog.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return PaginatedAuditLogsResponse(
        items=[AuditLogItem.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
