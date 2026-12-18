"""Server-side authentication, CSRF validation, and RBAC dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import User, UserRole, UserSession, UserStatus
from app.auth.security import constant_time_equals, ensure_utc, hash_token
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db

UNSAFE_HTTP_METHODS: frozenset[str] = frozenset({"POST", "PUT", "PATCH", "DELETE"})


@dataclass(frozen=True)
class AuthContext:
    """Resolved active user and current session."""

    user: User
    session: UserSession


def get_auth_context(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthContext:
    """Authenticate caller from HttpOnly session cookie and enforce CSRF on unsafe methods."""
    raw_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not raw_token:
        raise AppError(
            code="unauthenticated",
            message="Authentication required.",
            status_code=401,
        )

    token_digest = hash_token(raw_token)
    session = db.execute(
        select(UserSession).where(
            UserSession.token_hash == token_digest,
            UserSession.revoked_at.is_(None),
        )
    ).scalar_one_or_none()

    if session is None:
        raise AppError(
            code="invalid_session",
            message="Session is invalid or has been signed out.",
            status_code=401,
        )

    now = datetime.now(UTC)
    if ensure_utc(session.expires_at) <= now:
        session.revoked_at = now
        db.commit()
        raise AppError(
            code="session_expired",
            message="Session has expired. Please sign in again.",
            status_code=401,
        )

    user = db.execute(select(User).where(User.id == session.user_id)).scalar_one_or_none()
    if user is None or user.status != UserStatus.ACTIVE.value:
        raise AppError(
            code="account_inactive",
            message="Account is not active.",
            status_code=403,
        )

    if request.method.upper() in UNSAFE_HTTP_METHODS:
        header_csrf = request.headers.get("X-CSRF-Token", "")
        if not header_csrf or not constant_time_equals(header_csrf, session.csrf_token):
            raise AppError(
                code="csrf_invalid",
                message="Invalid or missing CSRF token.",
                status_code=403,
            )

    return AuthContext(user=user, session=session)


def get_current_user(
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> User:
    """Return the authenticated active User."""
    return auth.user


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    """Build a FastAPI dependency enforcing server-side role authorization."""
    allowed_values = frozenset(role.value for role in allowed_roles)

    def role_guard(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_values:
            raise AppError(
                code="forbidden",
                message="You do not have permission to access this resource.",
                status_code=403,
            )
        return current_user

    return role_guard
