"""Cryptographic helpers for Argon2id passwords, opaque session tokens, and TOTP MFA."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime

import pyotp
from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

_ARGON2_HASHER = PasswordHasher(time_cost=3, memory_cost=65536, parallelism=4, type=Type.ID)


def hash_password(password: str) -> str:
    """Hash a plaintext password using Argon2id."""
    return _ARGON2_HASHER.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    """Verify a plaintext password against an Argon2id hash in constant time."""
    try:
        return bool(_ARGON2_HASHER.verify(password_hash, password))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_needs_rehash(password_hash: str) -> bool:
    """Return True if an Argon2id hash should be upgraded to current parameters."""
    return bool(_ARGON2_HASHER.check_needs_rehash(password_hash))


def generate_opaque_token() -> str:
    """Generate a high-entropy URL-safe opaque token."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Compute SHA-256 hex digest of an opaque token for database storage."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def constant_time_equals(a: str, b: str) -> bool:
    """Compare two secrets or CSRF tokens in constant time."""
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes or aware datetimes to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def generate_mfa_secret() -> str:
    """Generate a Base32 TOTP secret for authenticator apps."""
    return pyotp.random_base32()


def build_mfa_provisioning_uri(secret: str, email: str, issuer: str = "BharatLaw AI") -> str:
    """Build an otpauth:// URI for QR/authenticator enrollment."""
    return pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=issuer)


def verify_totp_code(secret: str, code: str) -> bool:
    """Verify a 6-digit TOTP code allowing 1 step clock skew."""
    cleaned = code.strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return False
    return bool(pyotp.TOTP(secret).verify(cleaned, valid_window=1))
