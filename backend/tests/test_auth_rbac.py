"""Phase 1 tests: signup, verification, sessions, CSRF, reset, MFA, CLI, rate limit, RBAC."""

import uuid

import pyotp
from app.auth.email_service import DevOutboxEmailAdapter
from app.auth.models import AuditLog, UserRole, UserStatus
from app.auth.rate_limit import RateLimiter, get_rate_limiter
from app.cli import seed_admin_user
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


def _signup_and_verify(
    client: TestClient,
    outbox: DevOutboxEmailAdapter,
    *,
    email: str,
    full_name: str = "Fictional Citizen",
    password: str = "StrongLegalPass123",
    role: str = "user",
) -> str:
    resp = client.post(
        "/api/v1/auth/signup",
        json={
            "email": email,
            "full_name": full_name,
            "password": password,
            "role": role,
            "accepted_online_notice": True,
        },
    )
    assert resp.status_code == 201
    user_id = str(resp.json()["user"]["id"])

    token = outbox.messages[-1].token
    verify_resp = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert verify_resp.status_code == 200
    return user_id


def test_signup_validation_and_role_escalation_blocked(client: TestClient) -> None:
    """Signup rejects missing online disclosure, weak passwords, and admin roles."""
    no_notice = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "citizen1@example.com",
            "full_name": "Aarav Test",
            "password": "StrongLegalPass123",
            "role": "user",
            "accepted_online_notice": False,
        },
    )
    assert no_notice.status_code == 400
    assert no_notice.json()["code"] == "online_notice_required"

    admin_attempt = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "attacker@example.com",
            "full_name": "Attacker Test",
            "password": "StrongLegalPass123",
            "role": "admin",
            "accepted_online_notice": True,
        },
    )
    assert admin_attempt.status_code == 403
    assert admin_attempt.json()["code"] == "forbidden_role"

    weak_pw = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "weak@example.com",
            "full_name": "Weak Test",
            "password": "short",
            "role": "user",
            "accepted_online_notice": True,
        },
    )
    assert weak_pw.status_code == 422


def test_full_auth_lifecycle_cookies_csrf_and_logout(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Unverified login fails; verified login sets HttpOnly/CSRF cookies; logout revokes."""
    signup_resp = client.post(
        "/api/v1/auth/signup",
        json={
            "email": "advocate@example.com",
            "full_name": "Meera Fictional",
            "password": "StrongLegalPass123",
            "role": "advocate",
            "accepted_online_notice": True,
        },
    )
    assert signup_resp.status_code == 201

    pre_verify_login = client.post(
        "/api/v1/auth/login",
        json={"email": "advocate@example.com", "password": "StrongLegalPass123"},
    )
    assert pre_verify_login.status_code == 403
    assert pre_verify_login.json()["code"] == "email_unverified"

    verify_token = dev_email_outbox.messages[-1].token
    assert client.post("/api/v1/auth/verify-email", json={"token": verify_token}).status_code == 200

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "advocate@example.com", "password": "StrongLegalPass123"},
    )
    assert login_resp.status_code == 200
    body = login_resp.json()
    assert body["user"]["role"] == "advocate"
    assert "password_hash" not in body["user"]
    assert "mfa_secret" not in body["user"]
    csrf_token = body["csrf_token"]
    assert "bharatlaw_session" in client.cookies

    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["user"]["email"] == "advocate@example.com"

    # Unsafe request without X-CSRF-Token must fail with 403
    bad_logout = client.post("/api/v1/auth/logout")
    assert bad_logout.status_code == 403
    assert bad_logout.json()["code"] == "csrf_invalid"

    # Valid CSRF token logs out and invalidates session
    good_logout = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})
    assert good_logout.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401


def test_password_reset_revokes_existing_sessions(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
) -> None:
    """Completing password reset rotates password and revokes active sessions."""
    _signup_and_verify(client, dev_email_outbox, email="resetuser@example.com")

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "resetuser@example.com", "password": "StrongLegalPass123"},
    )
    assert login_resp.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200

    # Unknown and known emails both return uniform 200 message
    unknown_forgot = client.post(
        "/api/v1/auth/forgot-password", json={"email": "nobody@example.com"}
    )
    known_forgot = client.post(
        "/api/v1/auth/forgot-password", json={"email": "resetuser@example.com"}
    )
    assert unknown_forgot.status_code == 200
    assert known_forgot.status_code == 200
    assert unknown_forgot.json() == known_forgot.json()

    reset_token = dev_email_outbox.messages[-1].token
    reset_resp = client.post(
        "/api/v1/auth/reset-password",
        json={"token": reset_token, "new_password": "NewStrongPass456"},
    )
    assert reset_resp.status_code == 200

    # Previous session cookie is now revoked
    assert client.get("/api/v1/auth/me").status_code == 401

    # Old password fails, new password succeeds
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "resetuser@example.com", "password": "StrongLegalPass123"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "resetuser@example.com", "password": "NewStrongPass456"},
        ).status_code
        == 200
    )


def test_admin_cli_seed_and_totp_mfa_flow(
    client: TestClient,
    test_db_session: Session,
) -> None:
    """CLI seeds admin idempotently; enabling TOTP enforces MFA on subsequent logins."""
    admin1, created1, _ = seed_admin_user(
        test_db_session,
        email="admin@example.org",
        full_name="Lead Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    admin2, created2, _ = seed_admin_user(
        test_db_session,
        email="admin@example.org",
        full_name="Lead Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    assert created1 is True
    assert created2 is False
    assert admin1.id == admin2.id

    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.org", "password": "AdminStrongPassword123"},
    )
    assert login_resp.status_code == 200
    csrf_token = login_resp.json()["csrf_token"]

    setup_resp = client.post("/api/v1/auth/mfa/setup", headers={"X-CSRF-Token": csrf_token})
    assert setup_resp.status_code == 200
    secret = setup_resp.json()["secret"]

    totp = pyotp.TOTP(secret)
    verify_resp = client.post(
        "/api/v1/auth/mfa/verify",
        json={"code": totp.now()},
        headers={"X-CSRF-Token": csrf_token},
    )
    assert verify_resp.status_code == 200

    client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})

    missing_mfa = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.org", "password": "AdminStrongPassword123"},
    )
    assert missing_mfa.status_code == 401
    assert missing_mfa.json()["code"] == "mfa_required"

    valid_mfa = client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.org",
            "password": "AdminStrongPassword123",
            "totp_code": totp.now(),
        },
    )
    assert valid_mfa.status_code == 200


def test_normal_user_and_advocate_get_403_on_every_admin_route(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
    test_db_session: Session,
) -> None:
    """Acceptance gate: unauthenticated gets 401; user/advocate get 403 on all admin APIs."""
    fake_id = str(uuid.uuid4())
    admin_routes = [
        ("GET", "/api/v1/admin/overview", None),
        ("GET", "/api/v1/admin/users", None),
        ("PATCH", f"/api/v1/admin/users/{fake_id}/role", {"role": "admin"}),
        ("GET", "/api/v1/admin/audit-logs", None),
    ]

    # Unauthenticated -> 401
    for method, path, payload in admin_routes:
        resp = client.request(method, path, json=payload)
        assert resp.status_code == 401, f"Expected 401 for unauthenticated {method} {path}"

    # Normal user & Advocate -> 403 on EVERY admin route
    for role in ("user", "advocate"):
        email = f"{role}_rbac@example.com"
        _signup_and_verify(client, dev_email_outbox, email=email, role=role)
        login_resp = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "StrongLegalPass123"},
        )
        assert login_resp.status_code == 200
        csrf_token = login_resp.json()["csrf_token"]

        for method, path, payload in admin_routes:
            resp = client.request(
                method,
                path,
                json=payload,
                headers={"X-CSRF-Token": csrf_token},
            )
            assert resp.status_code == 403, f"Expected 403 for {role} on {method} {path}"

        client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_token})

    # Seed admin + verify admin access, super_admin escalation guard, and suspension revokes session
    seed_admin_user(
        test_db_session,
        email="gov_admin@example.org",
        full_name="Governance Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    target_user_id = _signup_and_verify(
        client, dev_email_outbox, email="target_user@example.com", role="user"
    )

    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "gov_admin@example.org", "password": "AdminStrongPassword123"},
    )
    admin_csrf = admin_login.json()["csrf_token"]
    headers = {"X-CSRF-Token": admin_csrf}

    assert client.get("/api/v1/admin/overview").status_code == 200
    assert client.get("/api/v1/admin/users").status_code == 200
    assert client.get("/api/v1/admin/audit-logs").status_code == 200

    # Regular admin cannot escalate to super_admin
    escalation = client.patch(
        f"/api/v1/admin/users/{target_user_id}/role",
        json={"role": "super_admin", "reason": "Unauthorized escalation attempt"},
        headers=headers,
    )
    assert escalation.status_code == 403

    # Regular admin can promote user to reviewer
    promote = client.patch(
        f"/api/v1/admin/users/{target_user_id}/role",
        json={"role": "reviewer", "reason": "Approved legal reviewer"},
        headers=headers,
    )
    assert promote.status_code == 200
    assert promote.json()["role"] == "reviewer"

    # Audit log never stores passwords
    logs = test_db_session.execute(select(AuditLog)).scalars().all()
    assert len(logs) >= 3
    for entry in logs:
        assert "StrongLegalPass123" not in str(entry.after_json or "")
        assert "AdminStrongPassword123" not in str(entry.after_json or "")


def test_login_rate_limiting_enforced(client: TestClient) -> None:
    """Repeated failed logins trigger 429 rate_limited."""
    tight_limiter = RateLimiter(redis_url="memory://", max_requests=3, window_seconds=60)
    app = client.app
    app.dependency_overrides[get_rate_limiter] = lambda: tight_limiter  # type: ignore[attr-defined]

    for _ in range(3):
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "nobody@example.com", "password": "WrongPassword123"},
        )
        assert resp.status_code == 401

    blocked = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "WrongPassword123"},
    )
    assert blocked.status_code == 429
    assert blocked.json()["code"] == "rate_limited"


def test_suspending_user_revokes_active_sessions(
    client: TestClient,
    dev_email_outbox: DevOutboxEmailAdapter,
    test_db_session: Session,
) -> None:
    """Suspending a user immediately blocks active sessions on subsequent requests."""
    target_id = _signup_and_verify(client, dev_email_outbox, email="suspendme@example.com")
    user_login = client.post(
        "/api/v1/auth/login",
        json={"email": "suspendme@example.com", "password": "StrongLegalPass123"},
    )
    assert user_login.status_code == 200
    user_session_cookie = client.cookies.get("bharatlaw_session")
    assert user_session_cookie is not None

    seed_admin_user(
        test_db_session,
        email="suspend_admin@example.org",
        full_name="Suspend Admin",
        password="AdminStrongPassword123",
        role=UserRole.ADMIN,
    )
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "suspend_admin@example.org", "password": "AdminStrongPassword123"},
    )
    admin_csrf = admin_login.json()["csrf_token"]

    suspend_resp = client.patch(
        f"/api/v1/admin/users/{target_id}/role",
        json={"status": UserStatus.SUSPENDED.value, "reason": "Policy violation"},
        headers={"X-CSRF-Token": admin_csrf},
    )
    assert suspend_resp.status_code == 200

    # Re-use suspended user's earlier session cookie
    client.cookies.clear()
    client.cookies.set("bharatlaw_session", user_session_cookie)
    assert client.get("/api/v1/auth/me").status_code == 401
