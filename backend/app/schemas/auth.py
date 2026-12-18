"""Pydantic v2 request and response schemas for authentication and MFA."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.auth.models import UserRole, UserStatus


def _validate_strong_password(value: str) -> str:
    if len(value) < 12 or len(value) > 128:
        raise ValueError("Password must be between 12 and 128 characters")
    if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
        raise ValueError("Password must include at least one letter and one digit")
    return value


class UserPublic(BaseModel):
    """Publicly safe user representation (never includes password_hash or mfa_secret)."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    status: UserStatus
    mfa_enabled: bool
    email_verified_at: datetime | None
    created_at: datetime


class SignupRequest(BaseModel):
    """Account registration payload."""

    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=12, max_length=128)
    role: UserRole = UserRole.USER
    accepted_online_notice: bool

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return _validate_strong_password(value)


class SignupResponse(BaseModel):
    """Response returned after registration."""

    user: UserPublic
    email_verification_sent: bool
    delivery_mode: str
    message: str


class VerifyEmailRequest(BaseModel):
    """Email verification token payload."""

    token: str = Field(min_length=16, max_length=256)


class ResendVerificationRequest(BaseModel):
    """Resend verification link request."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class LoginRequest(BaseModel):
    """Credentials + optional TOTP code for MFA-enabled accounts."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, max_length=16)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class AuthSessionResponse(BaseModel):
    """Authenticated user and CSRF token response."""

    user: UserPublic
    csrf_token: str


class ForgotPasswordRequest(BaseModel):
    """Password reset initiation payload."""

    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class ResetPasswordRequest(BaseModel):
    """Password reset completion payload."""

    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        return _validate_strong_password(value)


class MessageResponse(BaseModel):
    """Simple confirmation message response."""

    message: str


class MFASetupResponse(BaseModel):
    """TOTP enrollment secret and authenticator URI."""

    secret: str
    provisioning_uri: str


class MFAVerifyRequest(BaseModel):
    """6-digit TOTP code to finalize or disable MFA."""

    code: str = Field(min_length=6, max_length=16)
