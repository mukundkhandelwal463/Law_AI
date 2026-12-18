"""Administrative CLI commands for BharatLaw AI (e.g. seeding initial admin accounts)."""

import argparse
import sys
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.audit import record_audit_log
from app.auth.models import User, UserRole, UserStatus
from app.auth.security import build_mfa_provisioning_uri, generate_mfa_secret, hash_password
from app.db.session import get_session_factory


def seed_admin_user(
    db: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    role: UserRole = UserRole.ADMIN,
    enable_mfa: bool = False,
) -> tuple[User, bool, str | None]:
    """Create or verify an administrative account idempotently.

    Returns (user, created, mfa_provisioning_uri).
    """
    if role not in (UserRole.REVIEWER, UserRole.ADMIN, UserRole.SUPER_ADMIN):
        raise ValueError("CLI seed role must be reviewer, admin, or super_admin")
    if (
        len(password) < 12
        or not any(c.isalpha() for c in password)
        or not any(c.isdigit() for c in password)
    ):
        raise ValueError("Admin password must be at least 12 characters with letters and digits")

    normalized_email = email.strip().lower()
    existing = db.execute(select(User).where(User.email == normalized_email)).scalar_one_or_none()
    if existing is not None:
        return existing, False, None

    now = datetime.now(UTC)
    mfa_secret = generate_mfa_secret() if enable_mfa else None
    user = User(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        role=role.value,
        status=UserStatus.ACTIVE.value,
        email_verified_at=now,
        accepted_online_notice_at=now,
        mfa_enabled=enable_mfa,
        mfa_secret=mfa_secret,
    )
    db.add(user)
    db.flush()
    record_audit_log(
        db,
        actor_id=user.id,
        action="cli.seed_admin",
        entity="user",
        entity_id=str(user.id),
        after={"role": user.role, "mfa_enabled": user.mfa_enabled},
        request_id="cli",
    )
    db.commit()
    db.refresh(user)

    uri = build_mfa_provisioning_uri(mfa_secret, user.email) if mfa_secret else None
    return user, True, uri


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(prog="bharatlaw-cli", description="BharatLaw AI Admin CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    seed_parser = subparsers.add_parser("seed-admin", help="Seed an initial admin/reviewer user")
    seed_parser.add_argument("--email", required=True)
    seed_parser.add_argument("--full-name", required=True)
    seed_parser.add_argument("--password", required=True)
    seed_parser.add_argument(
        "--role",
        default=UserRole.ADMIN.value,
        choices=[UserRole.REVIEWER.value, UserRole.ADMIN.value, UserRole.SUPER_ADMIN.value],
    )
    seed_parser.add_argument("--enable-mfa", action="store_true")

    args = parser.parse_args(argv)
    if args.command == "seed-admin":
        session = get_session_factory()()
        try:
            user, created, uri = seed_admin_user(
                session,
                email=args.email,
                full_name=args.full_name,
                password=args.password,
                role=UserRole(args.role),
                enable_mfa=bool(args.enable_mfa),
            )
            action = "Created" if created else "Already exists"
            print(f"{action}: {user.email} (role={user.role}, status={user.status})")
            if uri:
                print(f"MFA Provisioning URI (store securely): {uri}")
            return 0
        finally:
            session.close()
    return 1


if __name__ == "__main__":
    sys.exit(main())
