"""Authentication, email verification, password reset, sessions, and MFA routes."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.auth.dependencies import AuthContext, get_auth_context
from app.auth.dpdp import build_dpdp_export, build_privacy_summary, erase_user_account
from app.auth.email_service import EmailAdapter, OutgoingEmail, get_email_adapter
from app.auth.models import (
    SELF_ASSIGNABLE_ROLES,
    AuthToken,
    TokenPurpose,
    User,
    UserSession,
    UserStatus,
)
from app.auth.rate_limit import RateLimiter, get_rate_limiter
from app.auth.security import (
    build_mfa_provisioning_uri,
    ensure_utc,
    generate_mfa_secret,
    generate_opaque_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
    verify_totp_code,
)
from app.core.adapters import ObjectStorage
from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.db.session import get_db
from app.ingestion.service import get_object_storage
from app.schemas.auth import (
    AuthSessionResponse,
    DpdpEraseRequest,
    DpdpExportResponse,
    DpdpPrivacySummaryResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    MFASetupResponse,
    MFAVerifyRequest,
    ResendVerificationRequest,
    ResetPasswordRequest,
    SignupRequest,
    SignupResponse,
    UserPublic,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if forwarded:
        return forwarded[:64]
    if request.client and request.client.host:
        return request.client.host[:64]
    return "unknown"


def _request_id(request: Request) -> str:
    return str(getattr(request.state, "request_id", "unknown"))


def _set_auth_cookies(
    response: Response,
    settings: Settings,
    raw_session_token: str,
    csrf_token: str,
) -> None:
    max_age = settings.SESSION_TTL_HOURS * 3600
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_session_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure_enabled,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure_enabled,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")


def _issue_verification_email(
    db: Session,
    user: User,
    settings: Settings,
    email_adapter: EmailAdapter,
) -> None:
    raw_token = generate_opaque_token()
    db.add(
        AuthToken(
            user_id=user.id,
            purpose=TokenPurpose.EMAIL_VERIFY.value,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
    )
    verify_url = f"{settings.PUBLIC_APP_URL.rstrip('/')}/verify-email?token={raw_token}"
    email_adapter.send(
        OutgoingEmail(
            to_email=user.email,
            subject="Verify your BharatLaw AI email address",
            body_text=(
                f"Welcome to BharatLaw AI.\n\n"
                f"Verify your email within 24 hours by opening:\n{verify_url}\n\n"
                f"Note: BharatLaw AI is a research tool and not legal advice."
            ),
            purpose=TokenPurpose.EMAIL_VERIFY.value,
            action_url=verify_url,
            token=raw_token,
        )
    )


@router.post(
    "/signup",
    response_model=SignupResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user or advocate account",
)
def signup(
    payload: SignupRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    email_adapter: Annotated[EmailAdapter, Depends(get_email_adapter)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> SignupResponse:
    """Register a standard/advocate user and send email verification."""
    limiter.check(f"signup:{_client_ip(request)}")

    if payload.role not in SELF_ASSIGNABLE_ROLES:
        raise AppError(
            code="forbidden_role",
            message="Administrative roles cannot be assigned during signup.",
            status_code=403,
        )
    if not payload.accepted_online_notice:
        raise AppError(
            code="online_notice_required",
            message="You must acknowledge the online server processing and legal notice.",
            status_code=400,
        )

    existing = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if existing is not None:
        raise AppError(
            code="email_already_registered",
            message="An account with this email already exists.",
            status_code=409,
        )

    now = datetime.now(UTC)
    is_offline = settings.APP_MODE == "offline"
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
        role=payload.role.value,
        status=UserStatus.ACTIVE.value if is_offline else UserStatus.PENDING_VERIFICATION.value,
        email_verified_at=now if is_offline else None,
        accepted_online_notice_at=now,
    )
    db.add(user)
    db.flush()

    if not is_offline:
        _issue_verification_email(db, user, settings, email_adapter)
    record_audit_log(
        db,
        actor_id=user.id,
        action="auth.signup",
        entity="user",
        entity_id=str(user.id),
        after={"role": user.role, "status": user.status, "offline_auto_verified": is_offline},
        request_id=_request_id(request),
    )
    db.commit()
    db.refresh(user)

    if is_offline:
        return SignupResponse(
            user=UserPublic.model_validate(user),
            email_verification_sent=False,
            delivery_mode="local_offline",
            message="Local offline account created and activated. You can sign in right away.",
        )

    return SignupResponse(
        user=UserPublic.model_validate(user),
        email_verification_sent=True,
        delivery_mode=email_adapter.delivery_mode,
        message=(
            "Account created. Complete email verification before signing in "
            f"(delivery: {email_adapter.delivery_mode})."
        ),
    )


@router.post("/verify-email", response_model=MessageResponse, summary="Verify email token")
def verify_email(
    payload: VerifyEmailRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> MessageResponse:
    """Confirm user email ownership using a single-use token."""
    limiter.check(f"verify_email:{_client_ip(request)}")
    token_record = db.execute(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(payload.token),
            AuthToken.purpose == TokenPurpose.EMAIL_VERIFY.value,
            AuthToken.used_at.is_(None),
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if token_record is None or ensure_utc(token_record.expires_at) <= now:
        raise AppError(
            code="invalid_or_expired_token",
            message="Verification token is invalid or has expired.",
            status_code=400,
        )

    user = db.execute(select(User).where(User.id == token_record.user_id)).scalar_one_or_none()
    if user is None:
        raise AppError(code="user_not_found", message="Account no longer exists.", status_code=404)

    token_record.used_at = now
    if user.status == UserStatus.PENDING_VERIFICATION.value:
        user.status = UserStatus.ACTIVE.value
    user.email_verified_at = now

    record_audit_log(
        db,
        actor_id=user.id,
        action="auth.verify_email",
        entity="user",
        entity_id=str(user.id),
        after={"status": user.status},
        request_id=_request_id(request),
    )
    db.commit()
    return MessageResponse(message="Email verified successfully. You may now sign in.")


@router.post(
    "/resend-verification",
    response_model=MessageResponse,
    summary="Resend verification email",
)
def resend_verification(
    payload: ResendVerificationRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    email_adapter: Annotated[EmailAdapter, Depends(get_email_adapter)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> MessageResponse:
    """Issue a new email verification link without leaking whether an account exists."""
    limiter.check(f"resend_verify:{_client_ip(request)}")
    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is not None and user.status == UserStatus.PENDING_VERIFICATION.value:
        _issue_verification_email(db, user, settings, email_adapter)
        db.commit()

    return MessageResponse(
        message="If an unverified account matches that email, a verification link has been sent."
    )


@router.post("/login", response_model=AuthSessionResponse, summary="Sign in with session cookie")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> AuthSessionResponse:
    """Authenticate email/password (and TOTP if enabled) and issue HttpOnly session cookies."""
    client_ip = _client_ip(request)
    limiter.check(f"login_ip:{client_ip}")
    limiter.check(f"login_acct:{client_ip}:{payload.email}")

    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is None or not verify_password(user.password_hash, payload.password):
        record_audit_log(
            db,
            actor_id=user.id if user else None,
            action="auth.login_failed",
            entity="user",
            entity_id=str(user.id) if user else None,
            after={"reason": "invalid_credentials"},
            request_id=_request_id(request),
        )
        db.commit()
        raise AppError(
            code="invalid_credentials",
            message="Invalid email or password.",
            status_code=401,
        )

    if user.status == UserStatus.PENDING_VERIFICATION.value:
        if settings.APP_MODE == "offline":
            user.status = UserStatus.ACTIVE.value
            user.email_verified_at = user.email_verified_at or datetime.now(UTC)
        else:
            raise AppError(
                code="email_unverified",
                message="Please verify your email address before signing in.",
                status_code=403,
            )
    if user.status == UserStatus.SUSPENDED.value:
        raise AppError(
            code="account_suspended",
            message="This account has been suspended. Contact an administrator.",
            status_code=403,
        )

    if user.mfa_enabled:
        if not payload.totp_code:
            raise AppError(
                code="mfa_required",
                message="Multi-factor authentication code is required.",
                status_code=401,
            )
        if not user.mfa_secret or not verify_totp_code(user.mfa_secret, payload.totp_code):
            record_audit_log(
                db,
                actor_id=user.id,
                action="auth.mfa_failed",
                entity="user",
                entity_id=str(user.id),
                request_id=_request_id(request),
            )
            db.commit()
            raise AppError(
                code="invalid_mfa_code",
                message="Invalid multi-factor authentication code.",
                status_code=401,
            )

    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)

    raw_session_token = generate_opaque_token()
    csrf_token = generate_opaque_token()
    expires_at = datetime.now(UTC) + timedelta(hours=settings.SESSION_TTL_HOURS)

    session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        csrf_token=csrf_token,
        expires_at=expires_at,
        ip_address=client_ip,
        user_agent=(request.headers.get("User-Agent") or "")[:255] or None,
    )
    db.add(session)
    record_audit_log(
        db,
        actor_id=user.id,
        action="auth.login",
        entity="session",
        entity_id=str(user.id),
        after={"role": user.role, "mfa_used": user.mfa_enabled},
        request_id=_request_id(request),
    )
    db.commit()

    _set_auth_cookies(response, settings, raw_session_token, csrf_token)
    return AuthSessionResponse(
        user=UserPublic.model_validate(user),
        csrf_token=csrf_token,
    )


@router.post("/logout", response_model=MessageResponse, summary="Revoke current session")
def logout(
    request: Request,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> MessageResponse:
    """Revoke the active session in DB and clear cookies."""
    auth.session.revoked_at = datetime.now(UTC)
    record_audit_log(
        db,
        actor_id=auth.user.id,
        action="auth.logout",
        entity="session",
        entity_id=str(auth.session.id),
        request_id=_request_id(request),
    )
    db.commit()
    _clear_auth_cookies(response, settings)
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=AuthSessionResponse, summary="Get authenticated user profile")
def me(
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> AuthSessionResponse:
    """Return authenticated user details and active CSRF token."""
    return AuthSessionResponse(
        user=UserPublic.model_validate(auth.user),
        csrf_token=auth.session.csrf_token,
    )


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Request password reset token",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
    db: Annotated[Session, Depends(get_db)],
    email_adapter: Annotated[EmailAdapter, Depends(get_email_adapter)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> MessageResponse:
    """Send password reset instructions without disclosing whether the email exists."""
    limiter.check(f"forgot_pw:{_client_ip(request)}")
    user = db.execute(select(User).where(User.email == payload.email)).scalar_one_or_none()
    if user is not None and user.status == UserStatus.ACTIVE.value:
        raw_token = generate_opaque_token()
        db.add(
            AuthToken(
                user_id=user.id,
                purpose=TokenPurpose.PASSWORD_RESET.value,
                token_hash=hash_token(raw_token),
                expires_at=datetime.now(UTC) + timedelta(minutes=30),
            )
        )
        reset_url = f"{settings.PUBLIC_APP_URL.rstrip('/')}/reset-password?token={raw_token}"
        email_adapter.send(
            OutgoingEmail(
                to_email=user.email,
                subject="Reset your BharatLaw AI password",
                body_text=(
                    f"Use this link within 30 minutes to reset your password:\n{reset_url}\n"
                ),
                purpose=TokenPurpose.PASSWORD_RESET.value,
                action_url=reset_url,
                token=raw_token,
            )
        )
        record_audit_log(
            db,
            actor_id=user.id,
            action="auth.forgot_password",
            entity="user",
            entity_id=str(user.id),
            request_id=_request_id(request),
        )
        db.commit()

    return MessageResponse(
        message="If an active account matches that email, password reset instructions were sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Complete password reset and revoke active sessions",
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    limiter: Annotated[RateLimiter, Depends(get_rate_limiter)],
) -> MessageResponse:
    """Reset password via one-time token and invalidate all active sessions."""
    limiter.check(f"reset_pw:{_client_ip(request)}")
    token_record = db.execute(
        select(AuthToken).where(
            AuthToken.token_hash == hash_token(payload.token),
            AuthToken.purpose == TokenPurpose.PASSWORD_RESET.value,
            AuthToken.used_at.is_(None),
        )
    ).scalar_one_or_none()

    now = datetime.now(UTC)
    if token_record is None or ensure_utc(token_record.expires_at) <= now:
        raise AppError(
            code="invalid_or_expired_token",
            message="Password reset token is invalid or has expired.",
            status_code=400,
        )

    user = db.execute(select(User).where(User.id == token_record.user_id)).scalar_one_or_none()
    if user is None:
        raise AppError(code="user_not_found", message="Account not found.", status_code=404)

    token_record.used_at = now
    user.password_hash = hash_password(payload.new_password)
    db.execute(
        update(UserSession)
        .where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    record_audit_log(
        db,
        actor_id=user.id,
        action="auth.reset_password",
        entity="user",
        entity_id=str(user.id),
        request_id=_request_id(request),
    )
    db.commit()
    return MessageResponse(message="Password updated. Please sign in with your new password.")


@router.post("/mfa/setup", response_model=MFASetupResponse, summary="Begin TOTP MFA enrollment")
def mfa_setup(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> MFASetupResponse:
    """Generate a TOTP secret (remains disabled until verified with a live code)."""
    secret = generate_mfa_secret()
    auth.user.mfa_secret = secret
    auth.user.mfa_enabled = False
    record_audit_log(
        db,
        actor_id=auth.user.id,
        action="auth.mfa_setup_initiated",
        entity="user",
        entity_id=str(auth.user.id),
        request_id=_request_id(request),
    )
    db.commit()
    return MFASetupResponse(
        secret=secret,
        provisioning_uri=build_mfa_provisioning_uri(secret, auth.user.email),
    )


@router.post("/mfa/verify", response_model=MessageResponse, summary="Enable TOTP MFA")
def mfa_verify(
    payload: MFAVerifyRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> MessageResponse:
    """Verify a TOTP code and activate MFA on the current account."""
    if not auth.user.mfa_secret or not verify_totp_code(auth.user.mfa_secret, payload.code):
        raise AppError(
            code="invalid_mfa_code",
            message="Invalid TOTP verification code.",
            status_code=400,
        )

    auth.user.mfa_enabled = True
    record_audit_log(
        db,
        actor_id=auth.user.id,
        action="auth.mfa_enabled",
        entity="user",
        entity_id=str(auth.user.id),
        request_id=_request_id(request),
    )
    db.commit()
    return MessageResponse(message="Multi-factor authentication enabled.")


@router.get(
    "/me/privacy-summary",
    response_model=DpdpPrivacySummaryResponse,
    summary="View DPDP personal and private case workspace data inventory",
)
def dpdp_privacy_summary(
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> DpdpPrivacySummaryResponse:
    """Return owner-isolated data inventory and notice acceptance timestamp."""
    return build_privacy_summary(db, user=auth.user)


@router.get(
    "/me/export",
    response_model=DpdpExportResponse,
    summary="Download DPDP portability export of personal account and private case data",
)
def dpdp_data_export(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
) -> Response:
    """Export authenticated user's profile, cases, reports & chats (never credentials/secrets)."""
    payload = build_dpdp_export(db, user=auth.user, request_id=_request_id(request))
    return Response(
        content=payload.model_dump_json(indent=2),
        media_type="application/json",
        headers={
            "Content-Disposition": 'attachment; filename="bharatlaw-dpdp-export.json"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.delete(
    "/me",
    response_model=MessageResponse,
    summary="Permanently erase account, private case workspaces, files & sessions (DPDP)",
)
def dpdp_erase_account(
    payload: DpdpEraseRequest,
    request: Request,
    response: Response,
    db: Annotated[Session, Depends(get_db)],
    auth: Annotated[AuthContext, Depends(get_auth_context)],
    settings: Annotated[Settings, Depends(get_settings)],
    storage: Annotated[ObjectStorage, Depends(get_object_storage)],
) -> MessageResponse:
    """Verify credentials & erase user account, owned DB rows, and private storage artifacts."""
    erase_user_account(
        db,
        user=auth.user,
        password=payload.password,
        confirm_phrase=payload.confirm_phrase,
        storage=storage,
        request_id=_request_id(request),
    )
    _clear_auth_cookies(response, settings)
    return MessageResponse(
        message=(
            "Account and all associated private workspaces, files, and chats permanently erased."
        )
    )
