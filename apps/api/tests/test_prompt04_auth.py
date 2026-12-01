from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from core_shared.models import AuditLog
from modules.users_auth.dependencies import has_permission
from modules.users_auth.models import AuthSession, User


async def _register_and_verify(
    client: AsyncClient,
    *,
    email: str,
    username: str,
    display_name: str = "Test User",
    full_name: str = "Nguyen Test",
    password: str = "StrongPass123",
) -> dict[str, object]:
    email_sender.sent_outbox.clear()
    reg_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "full_name": full_name,
            "display_name": display_name,
            "password": password,
            "accepted_terms": True,
        },
    )
    assert reg_res.status_code == 201
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None

    verify_res = await client.post(
        "/api/v1/auth/verify-email",
        json={"email": email, "token": otp},
    )
    assert verify_res.status_code == 200
    data = verify_res.json()["data"]
    return data  # type: ignore[no-any-return]


@pytest.mark.asyncio
async def test_register_validation_terms_and_duplicate(client: AsyncClient) -> None:
    bad_terms = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "terms@vyro.social",
            "username": "terms_user",
            "display_name": "Terms",
            "password": "StrongPass123",
            "accepted_terms": False,
        },
    )
    assert bad_terms.status_code == 422

    weak_pw = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "weak@vyro.social",
            "username": "weak_user",
            "display_name": "Weak",
            "password": "weak",
            "accepted_terms": True,
        },
    )
    assert weak_pw.status_code == 422

    tokens = await _register_and_verify(client, email="dup@vyro.social", username="dup_user")
    assert tokens["access_token"]

    dup_email = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "DUP@vyro.social",
            "username": "another_user",
            "display_name": "Dup",
            "password": "StrongPass123",
        },
    )
    assert dup_email.status_code == 409


@pytest.mark.asyncio
async def test_jwt_claims_tamper_and_expired_token(client: AsyncClient) -> None:
    tokens = await _register_and_verify(client, email="jwt@vyro.social", username="jwt_user")
    access_token = str(tokens["access_token"])
    settings = get_settings()

    decoded = jwt.decode(
        access_token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )
    assert decoded["iss"] == settings.jwt_issuer
    assert decoded["aud"] == settings.jwt_audience
    assert decoded["token_type"] == "access"
    assert decoded["jti"]

    # Token signed with wrong secret -> 401
    bad_sig = jwt.encode(
        {
            "sub": decoded["sub"],
            "role": "ADMIN",
            "token_type": "access",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "jti": "tamper123",
            "iat": int(datetime.now(UTC).timestamp()),
            "exp": int((datetime.now(UTC) + timedelta(minutes=5)).timestamp()),
        },
        "wrong-secret-key-wrong-secret-key",
        algorithm="HS256",
    )
    res_bad = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {bad_sig}"})
    assert res_bad.status_code == 401

    # Expired token -> 401
    expired = jwt.encode(
        {
            "sub": decoded["sub"],
            "role": "USER",
            "token_type": "access",
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
            "jti": "exp123",
            "iat": int((datetime.now(UTC) - timedelta(minutes=30)).timestamp()),
            "exp": int((datetime.now(UTC) - timedelta(minutes=10)).timestamp()),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    res_exp = await client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {expired}"})
    assert res_exp.status_code == 401


@pytest.mark.asyncio
async def test_login_lockout_and_audit_log(client: AsyncClient, db_session: AsyncSession) -> None:
    await _register_and_verify(client, email="lock@vyro.social", username="lock_user")

    for _ in range(4):
        res = await client.post(
            "/api/v1/auth/login",
            json={"identifier": "lock_user", "password": "WrongPassword123"},
        )
        assert res.status_code == 401

    fifth = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "lock_user", "password": "WrongPassword123"},
    )
    assert fifth.status_code == 423
    assert fifth.json()["error"]["code"] == "ACCOUNT_LOCKED"

    # Even correct password is rejected while locked
    while_locked = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "lock_user", "password": "StrongPass123"},
    )
    assert while_locked.status_code == 423

    # Clear lock timestamp manually in DB, then login resets failed attempts
    user = (await db_session.execute(select(User).where(User.username == "lock_user"))).scalar_one()
    user.locked_until = datetime.now(UTC) - timedelta(minutes=1)
    await db_session.commit()

    ok_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "lock_user", "password": "StrongPass123"},
    )
    assert ok_login.status_code == 200
    await db_session.refresh(user)
    assert user.failed_login_attempts == 0

    audit_actions = (
        (await db_session.execute(select(AuditLog.action).where(AuditLog.actor_id == user.id)))
        .scalars()
        .all()
    )
    assert "ACCOUNT_LOCKED" in audit_actions
    assert "LOGIN_SUCCESS" in audit_actions


@pytest.mark.asyncio
async def test_refresh_rotation_reuse_detection_and_sessions(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tokens1 = await _register_and_verify(client, email="sess@vyro.social", username="sess_user")
    access1 = str(tokens1["access_token"])
    refresh1 = str(tokens1["refresh_token"])

    # Login second device
    login2 = await client.post(
        "/api/v1/auth/login",
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/130.0"},
        json={"identifier": "sess_user", "password": "StrongPass123"},
    )
    assert login2.status_code == 200
    refresh2 = str(login2.json()["data"]["refresh_token"])

    # List sessions and check is_current flag
    sess_list = await client.get(
        "/api/v1/users/me/sessions",
        headers={"Authorization": f"Bearer {access1}", "X-Refresh-Token": refresh1},
    )
    assert sess_list.status_code == 200
    items = sess_list.json()["data"]
    assert len(items) == 2
    assert any(item["is_current"] for item in items)

    other_id = next(item["id"] for item in items if not item["is_current"])
    del_res = await client.delete(
        f"/api/v1/users/me/sessions/{other_id}",
        headers={"Authorization": f"Bearer {access1}"},
    )
    assert del_res.status_code == 200

    # Refreshing revoked second session triggers reuse detection on its family
    reuse_revoked = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})
    assert reuse_revoked.status_code == 401
    assert reuse_revoked.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

    # Rotate first session cleanly, then replay refresh1 -> whole family revoked
    rot_ok = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert rot_ok.status_code == 200
    new_refresh = str(rot_ok.json()["data"]["refresh_token"])

    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert replay.status_code == 401
    assert replay.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

    # Family child token also revoked now
    child_after_reuse = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh}
    )
    assert child_after_reuse.status_code == 401

    # Verify DB stores hashes only, never raw refresh tokens
    raw_rows = (await db_session.execute(select(AuthSession.refresh_token_hash))).scalars().all()
    assert refresh1 not in raw_rows
    assert new_refresh not in raw_rows


@pytest.mark.asyncio
async def test_change_password_and_logout_all(client: AsyncClient) -> None:
    tokens = await _register_and_verify(client, email="pw@vyro.social", username="pw_user")
    access = str(tokens["access_token"])
    refresh = str(tokens["refresh_token"])

    bad_cur = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {access}"},
        json={"current_password": "WrongOldPassword1", "new_password": "NewStrongPass456"},
    )
    assert bad_cur.status_code == 401

    ok_change = await client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {access}"},
        json={"current_password": "StrongPass123", "new_password": "NewStrongPass456"},
    )
    assert ok_change.status_code == 200

    # Old refresh token revoked after password change
    ref_after = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert ref_after.status_code == 401

    # Login with new password works
    new_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "pw_user", "password": "NewStrongPass456"},
    )
    assert new_login.status_code == 200
    new_access = str(new_login.json()["data"]["access_token"])
    new_refresh = str(new_login.json()["data"]["refresh_token"])

    out_all = await client.post(
        "/api/v1/auth/logout-all",
        headers={"Authorization": f"Bearer {new_access}"},
    )
    assert out_all.status_code == 200
    ref_after_logout = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": new_refresh}
    )
    assert ref_after_logout.status_code == 401


@pytest.mark.asyncio
async def test_rbac_permissions_and_profile_whitelist(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    assert has_permission("USER", "post:create")
    assert not has_permission("USER", "admin:audit_read")
    assert has_permission("MODERATOR", "admin:overview")
    assert not has_permission("MODERATOR", "admin:audit_read")
    assert has_permission("ADMIN", "admin:audit_read")
    assert has_permission("SUPER_ADMIN", "anything:at_all")

    tokens = await _register_and_verify(client, email="rbac@vyro.social", username="rbac_user")
    access = str(tokens["access_token"])

    # Normal user forbidden from admin overview & audit logs
    assert (
        await client.get(
            "/api/v1/admin/stats/overview", headers={"Authorization": f"Bearer {access}"}
        )
    ).status_code == 403
    assert (
        await client.get("/api/v1/admin/audit-logs", headers={"Authorization": f"Bearer {access}"})
    ).status_code == 403

    # Attempting to self-assign role via PATCH /users/me cannot elevate permissions
    patch_res = await client.patch(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {access}"},
        json={"full_name": "Updated Full Name", "display_name": "Updated", "role": "ADMIN"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["data"]["full_name"] == "Updated Full Name"

    user = (await db_session.execute(select(User).where(User.username == "rbac_user"))).scalar_one()
    assert user.role == "USER"

    # Security overview reflects role & permissions
    sec = await client.get(
        "/api/v1/users/me/security", headers={"Authorization": f"Bearer {access}"}
    )
    assert sec.status_code == 200
    assert sec.json()["data"]["role"] == "USER"
    assert "session:manage_own" in sec.json()["data"]["permissions"]

    # Promote to ADMIN in DB -> gains admin:audit_read
    user.role = "ADMIN"
    await db_session.commit()
    admin_audit = await client.get(
        "/api/v1/admin/audit-logs", headers={"Authorization": f"Bearer {access}"}
    )
    assert admin_audit.status_code == 200


@pytest.mark.asyncio
async def test_cors_allows_x_refresh_token_preflight(client: AsyncClient) -> None:
    preflight = await client.options(
        "/api/v1/users/me/sessions",
        headers={
            "Origin": "http://127.0.0.1:3000",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,x-refresh-token",
        },
    )
    assert preflight.status_code == 200
