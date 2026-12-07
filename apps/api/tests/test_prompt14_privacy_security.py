import io
import uuid
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from core_shared.storage import StorageAdapter
from main import _validate_production_secrets
from modules.ai_studio.models import AIMessage, AIThread, AIUserMemory
from modules.media_pipeline.processor import process_media_asset
from modules.privacy_security.crypto import generate_totp_code
from modules.privacy_security.models import (
    DataExportRequest,
    MfaSetting,
    PrivacyAuditLog,
)
from modules.social_feed.models import Post


def _make_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (24, 24), color=(99, 102, 241)).save(buf, format="PNG")
    return buf.getvalue()


async def _register_verified(
    client: AsyncClient, *, email: str, username: str, display_name: str
) -> tuple[str, str, uuid.UUID]:
    email_sender.sent_outbox.clear()
    r = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": "StrongPass123",
        },
    )
    assert r.status_code == 201, r.text
    uid = uuid.UUID(r.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    v = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert v.status_code == 200, v.text
    data = v.json()["data"]
    return str(data["access_token"]), str(data["refresh_token"]), uid


@pytest.mark.asyncio
async def test_private_account_granular_privacy_mentions_groups_and_discovery(
    client: AsyncClient,
) -> None:
    tok_a, _, uid_a = await _register_verified(
        client, email="p14a@vyro.test", username="p14_alice", display_name="P14 Alice"
    )
    tok_b, _, uid_b = await _register_verified(
        client, email="p14b@vyro.test", username="p14_bob", display_name="P14 Bob"
    )
    hdr_a = {"Authorization": f"Bearer {tok_a}"}
    hdr_b = {"Authorization": f"Bearer {tok_b}"}

    # Alice đặt quyền riêng tư: private, chặn mention/nhóm, ẩn discovery & followers
    upd = await client.patch(
        "/api/v1/users/me/privacy",
        headers=hdr_a,
        json={
            "is_private_account": True,
            "who_can_mention": "NOBODY",
            "who_can_add_to_group": "FOLLOWERS",
            "who_can_follow": "EVERYONE",
            "allow_profile_discovery": False,
            "show_followers_list": False,
            "default_post_visibility": "FOLLOWERS",
        },
    )
    assert upd.status_code == 200, upd.text
    pdata = upd.json()["data"]
    assert pdata["is_private_account"] is True
    assert pdata["who_can_mention"] == "NOBODY"
    assert pdata["who_can_add_to_group"] == "FOLLOWERS"
    assert pdata["allow_profile_discovery"] is False
    assert pdata["default_post_visibility"] == "FOLLOWERS"

    # Bài viết không truyền visibility tự áp dụng default_post_visibility=FOLLOWERS
    post_a = await client.post(
        "/api/v1/posts",
        headers=hdr_a,
        json={"post_type": "TEXT", "caption": "Nội dung mặc định followers"},
    )
    assert post_a.status_code == 201, post_a.text
    assert post_a.json()["data"]["visibility"] == "FOLLOWERS"

    # Tắt allow_profile_discovery => không xuất hiện trong search/users & search/suggestions
    srch = await client.get(
        "/api/v1/search?q=p14_alice&type=users",
        headers=hdr_b,
    )
    assert srch.status_code == 200
    assert all(u["username"] != "p14_alice" for u in srch.json()["data"]["users"])

    # Bob cố tạo nhóm thêm Alice khi who_can_add_to_group=FOLLOWERS và chưa follow -> 403
    grp = await client.post(
        "/api/v1/conversations",
        headers=hdr_b,
        json={
            "conv_type": "GROUP",
            "title": "Test Group",
            "participant_ids": [str(uid_a)],
        },
    )
    assert grp.status_code == 403, grp.text
    assert grp.json()["error"]["code"] == "GROUP_ADD_RESTRICTED"

    # Bob cố @mention Alice -> 403 MENTION_NOT_ALLOWED
    bad_mention = await client.post(
        "/api/v1/posts",
        headers=hdr_b,
        json={"post_type": "TEXT", "caption": "Xin chào @p14_alice nhé!"},
    )
    assert bad_mention.status_code == 403, bad_mention.text
    assert bad_mention.json()["error"]["code"] == "MENTION_NOT_ALLOWED"

    # Follow request + accept + show_followers_list=False + remove follower
    req_follow = await client.post(f"/api/v1/users/{uid_a}/follow", headers=hdr_b)
    assert req_follow.status_code == 200
    assert req_follow.json()["data"]["following_status"] == "PENDING"

    acc = await client.post(f"/api/v1/users/me/follow-requests/{uid_b}/accept", headers=hdr_a)
    assert acc.status_code == 200

    # Alice tắt show_followers_list nên ngay cả người khác gọi /followers bị 403
    flw_list = await client.get(f"/api/v1/users/{uid_a}/followers", headers=hdr_b)
    assert flw_list.status_code == 403

    # Alice xóa Bob khỏi danh sách follower
    rem = await client.delete(f"/api/v1/users/me/followers/{uid_b}", headers=hdr_a)
    assert rem.status_code == 200
    fstatus = await client.get(f"/api/v1/users/{uid_a}/follow-status", headers=hdr_b)
    assert fstatus.json()["data"]["following_status"] == "NONE"

    # Khi tắt who_can_follow="NOBODY", Bob không thể follow nữa -> 403
    await client.patch(
        "/api/v1/users/me/privacy",
        headers=hdr_a,
        json={"who_can_follow": "NOBODY"},
    )
    blocked_flw = await client.post(f"/api/v1/users/{uid_a}/follow", headers=hdr_b)
    assert blocked_flw.status_code == 403


@pytest.mark.asyncio
async def test_session_sid_immediate_revocation_csrf_and_production_secrets(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # 1. Production secret check fail-closed
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "dev-only-change-this-secret-key-in-production-32bytes")
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError):
            _validate_production_secrets()

        monkeypatch.setenv("JWT_SECRET_KEY", "x" * 48)
        monkeypatch.setenv("S3_SECRET_KEY", "super-strong-prod-s3-secret-key")
        get_settings.cache_clear()
        _validate_production_secrets()
    finally:
        monkeypatch.delenv("APP_ENV", raising=False)
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        monkeypatch.delenv("S3_SECRET_KEY", raising=False)
        get_settings.cache_clear()

    # 2. Multi-device login & instant sid invalidation
    tok1, ref1, _ = await _register_verified(
        client, email="p14sess@vyro.test", username="p14_sess", display_name="P14 Sess"
    )
    login2 = await client.post(
        "/api/v1/auth/login",
        headers={"User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0) Safari/604.1"},
        json={"identifier": "p14_sess", "password": "StrongPass123"},
    )
    assert login2.status_code == 200
    tok2 = login2.json()["data"]["access_token"]
    ref2 = login2.json()["data"]["refresh_token"]

    sess_res = await client.get(
        "/api/v1/users/me/sessions",
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert sess_res.status_code == 200
    sessions = sess_res.json()["data"]
    assert len(sessions) == 2
    other = next(s for s in sessions if not s["is_current"])
    assert any(s["is_current"] and s.get("device_label") for s in sessions)

    # Thu hồi phiên 1 -> Access Token 1 phải bị 401 SESSION_REVOKED ngay lập tức
    rev = await client.delete(
        f"/api/v1/users/me/sessions/{other['id']}",
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert rev.status_code == 200
    stale_call = await client.get(
        "/api/v1/users/me/privacy", headers={"Authorization": f"Bearer {tok1}"}
    )
    assert stale_call.status_code == 401
    assert stale_call.json()["error"]["code"] == "SESSION_REVOKED"

    # CSRF Origin check trên /auth/refresh với malicious origin -> 403
    bad_csrf = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "https://evil-attacker.example"},
        json={"refresh_token": ref2},
    )
    assert bad_csrf.status_code == 403
    assert bad_csrf.json()["error"]["code"] == "CSRF_ORIGIN_DENIED"

    # Legitimate origin được phép & refresh bình thường
    good_csrf = await client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "http://127.0.0.1:3000"},
        json={"refresh_token": ref2},
    )
    assert good_csrf.status_code == 200
    tok2_new = good_csrf.json()["data"]["access_token"]

    # Revoke all keeping current
    rev_all = await client.post(
        "/api/v1/users/me/sessions/revoke-all",
        headers={"Authorization": f"Bearer {tok2_new}"},
        json={"keep_current": True},
    )
    assert rev_all.status_code == 200
    still_ok = await client.get(
        "/api/v1/users/me/privacy",
        headers={"Authorization": f"Bearer {tok2_new}"},
    )
    assert still_ok.status_code == 200

    # Refresh token cũ bị replay -> 401 (đã bị thu hồi)
    replay = await client.post("/api/v1/auth/refresh", json={"refresh_token": ref1})
    assert replay.status_code == 401


@pytest.mark.asyncio
async def test_mfa_totp_recovery_codes_change_email_username_and_events(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok, _, uid = await _register_verified(
        client, email="p14mfa@vyro.test", username="p14_mfa", display_name="P14 MFA"
    )
    hdr = {"Authorization": f"Bearer {tok}"}

    # Setup TOTP MFA
    setup = await client.post(
        "/api/v1/users/me/mfa/setup", headers=hdr, json={"password": "StrongPass123"}
    )
    assert setup.status_code == 200, setup.text
    secret = setup.json()["data"]["secret"]
    assert "otpauth://totp/" in setup.json()["data"]["otpauth_uri"]

    # Secret lưu DB phải được mã hóa chứ không plaintext
    mfa_row = (
        await db_session.execute(select(MfaSetting).where(MfaSetting.user_id == uid))
    ).scalar_one()
    assert mfa_row.pending_secret_encrypted is not None
    assert secret not in mfa_row.pending_secret_encrypted

    # Verify TOTP enable
    totp_now = generate_totp_code(secret)
    ver = await client.post("/api/v1/users/me/mfa/verify", headers=hdr, json={"code": totp_now})
    assert ver.status_code == 200, ver.text
    recovery_codes = ver.json()["data"]["recovery_codes"]
    assert len(recovery_codes) == 8

    # Login với password -> 403 MFA_REQUIRED + challenge_token
    l_chal = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "p14_mfa", "password": "StrongPass123"},
    )
    assert l_chal.status_code == 403
    assert l_chal.json()["error"]["code"] == "MFA_REQUIRED"
    chal_tok = l_chal.json()["error"]["details"]["challenge_token"]

    # Verify bằng recovery code dùng 1 lần
    mfa_ok = await client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": chal_tok, "code": recovery_codes[0]},
    )
    assert mfa_ok.status_code == 200, mfa_ok.text
    assert mfa_ok.json()["data"]["access_token"]

    # Reuse cùng recovery code lần 2 -> 401 INVALID_MFA_CODE
    l_chal2 = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "p14_mfa", "password": "StrongPass123"},
    )
    chal_tok2 = l_chal2.json()["error"]["details"]["challenge_token"]
    reuse_rc = await client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": chal_tok2, "code": recovery_codes[0]},
    )
    assert reuse_rc.status_code == 401

    # Thay đổi Email có reauth + OTP
    email_sender.sent_outbox.clear()
    ch_email = await client.post(
        "/api/v1/users/me/change-email",
        headers=hdr,
        json={"current_password": "StrongPass123", "new_email": "p14mfa_new@vyro.test"},
    )
    assert ch_email.status_code == 200, ch_email.text
    email_otp = ch_email.json()["data"]["dev_otp_preview"]
    assert email_otp is not None
    ver_email = await client.post(
        "/api/v1/users/me/change-email/verify",
        headers=hdr,
        json={"token": email_otp},
    )
    assert ver_email.status_code == 200
    assert ver_email.json()["data"]["email"] == "p14mfa_new@vyro.test"

    # Thay đổi Username + kiểm tra Security Events
    ch_usr = await client.post(
        "/api/v1/users/me/change-username",
        headers=hdr,
        json={"current_password": "StrongPass123", "new_username": "p14_mfa_updated"},
    )
    assert ch_usr.status_code == 200
    assert ch_usr.json()["data"]["username"] == "p14_mfa_updated"

    evs = await client.get("/api/v1/users/me/security-events", headers=hdr)
    assert evs.status_code == 200
    ev_types = {e["event_type"] for e in evs.json()["data"]}
    assert {"MFA_ENABLED", "EMAIL_CHANGED", "USERNAME_CHANGED"}.issubset(ev_types)

    # Tắt MFA -> login chỉ bằng mật khẩu thành công trở lại
    dis = await client.request(
        "DELETE",
        "/api/v1/users/me/mfa",
        headers=hdr,
        json={"password": "StrongPass123", "code": recovery_codes[1]},
    )
    assert dis.status_code == 200
    plain_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "p14_mfa_updated", "password": "StrongPass123"},
    )
    assert plain_login.status_code == 200


@pytest.mark.asyncio
async def test_signed_private_media_data_export_isolation_and_ai_purge(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_a, _, uid_a = await _register_verified(
        client, email="p14expA@vyro.test", username="p14_exp_a", display_name="P14 Export A"
    )
    tok_b, _, uid_b = await _register_verified(
        client, email="p14expB@vyro.test", username="p14_exp_b", display_name="P14 Export B"
    )
    hdr_a = {"Authorization": f"Bearer {tok_a}"}
    hdr_b = {"Authorization": f"Bearer {tok_b}"}

    # 1. Signed expiring local private media URL check
    img_bytes = _make_png()
    init = await client.post(
        "/api/v1/media/uploads/init",
        headers=hdr_a,
        json={
            "media_kind": "IMAGE",
            "filename": "secret_doc.png",
            "declared_mime": "image/png",
            "size_bytes": len(img_bytes),
            "visibility": "PRIVATE",
        },
    )
    assert init.status_code == 201, init.text
    mid = init.json()["data"]["media_id"]
    up = await client.put(
        f"/api/v1/media/uploads/{mid}/chunks/1",
        headers=hdr_a,
        content=img_bytes,
    )
    assert up.status_code == 200
    comp = await client.post(
        f"/api/v1/media/uploads/{mid}/complete",
        headers=hdr_a,
        json={"parts": [{"part_number": 1, "etag": up.json()["data"]["etag"]}]},
    )
    assert comp.status_code in (200, 202), comp.text
    await process_media_asset(db_session, uuid.UUID(mid))

    # Đọc delivery link -> phải có ?expires=...&sig=... và từ chối chữ ký giả mạo
    dl_meta = await client.get(f"/api/v1/media/{mid}/delivery", headers=hdr_a)
    assert dl_meta.status_code == 200, dl_meta.text
    assert dl_meta.json()["data"]["is_signed"] is True
    signed_url = dl_meta.json()["data"]["url"]
    parsed = urlparse(signed_url)
    qs = parse_qs(parsed.query)
    assert "expires" in qs and "sig" in qs
    ok_media = await client.get(f"{parsed.path}?{parsed.query}", headers=hdr_a)
    assert ok_media.status_code == 200
    bad_media = await client.get(
        f"{parsed.path}?expires={qs['expires'][0]}&sig=tampered_sig",
        headers=hdr_a,
    )
    assert bad_media.status_code == 403

    # 2. Tạo tin nhắn từ Bob tới Alice + AI Thread/Memory cho kiểm cô lập Export & AI Delete
    conv = await client.post(
        "/api/v1/conversations",
        headers=hdr_b,
        json={"conv_type": "DIRECT", "participant_ids": [str(uid_a)]},
    )
    cid = conv.json()["data"]["id"]
    await client.post(
        f"/api/v1/conversations/{cid}/messages",
        headers=hdr_b,
        json={"body": "TIN NHAN BI MAT CUA BOB", "client_msg_id": "bob-secret-1"},
    )

    th = AIThread(user_id=uid_a, agent_type="GENERAL_ASSISTANT", title="AI Riêng")
    db_session.add(th)
    await db_session.flush()
    db_session.add(AIMessage(thread_id=th.id, role="user", content="Ghi nhớ cá nhân"))
    db_session.add(AIUserMemory(user_id=uid_a, memory_key="goal", memory_value="Tăng reach"))
    await db_session.commit()

    # Export dữ liệu Alice: không lộ tin nhắn Bob, User B không tải được export của Alice
    exp = await client.post("/api/v1/users/me/data-export", headers=hdr_a, json={})
    assert exp.status_code == 200, exp.text
    exp_data = exp.json()["data"]
    exp_id = exp_data["id"]
    exp_dl = urlparse(exp_data["download_url"])

    # User B cố xem detail và tải export của Alice -> 403
    b_detail = await client.get(f"/api/v1/users/me/data-export/{exp_id}", headers=hdr_b)
    assert b_detail.status_code == 403
    b_dl = await client.get(f"{exp_dl.path}?{exp_dl.query}", headers=hdr_b)
    assert b_dl.status_code == 403

    # Tampered signature bị 403
    bad_exp = await client.get(f"{exp_dl.path}?expires=9999999999&sig=bad", headers=hdr_a)
    assert bad_exp.status_code == 403

    # Alice tải hợp lệ -> chứa dữ liệu của Alice và không chứa TIN NHAN BI MAT CUA BOB
    ok_exp = await client.get(f"{exp_dl.path}?{exp_dl.query}", headers=hdr_a)
    assert ok_exp.status_code == 200
    assert b"TIN NHAN BI MAT CUA BOB" not in ok_exp.content
    assert b"p14_exp_a" in ok_exp.content

    # Delete AI data
    ai_before = await client.get("/api/v1/users/me/ai-privacy", headers=hdr_a)
    assert ai_before.json()["data"]["threads_count"] == 1
    assert ai_before.json()["data"]["memories_count"] == 1
    ai_del = await client.delete("/api/v1/users/me/ai-data", headers=hdr_a)
    assert ai_del.status_code == 200
    ai_after = await client.get("/api/v1/users/me/ai-privacy", headers=hdr_a)
    assert ai_after.json()["data"]["threads_count"] == 0
    assert ai_after.json()["data"]["memories_count"] == 0


@pytest.mark.asyncio
async def test_deactivation_permanent_deletion_retention_and_privacy_audit_logs(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_u, _, uid_u = await _register_verified(
        client, email="p14del@vyro.test", username="p14_del_user", display_name="P14 Delete"
    )
    tok_adm, _, uid_adm = await _register_verified(
        client, email="p14adm@vyro.test", username="p14_admin", display_name="P14 Admin"
    )
    from modules.users_auth.models import User

    adm = (await db_session.execute(select(User).where(User.id == uid_adm))).scalar_one()
    adm.role = "ADMIN"
    await db_session.commit()

    hdr_u = {"Authorization": f"Bearer {tok_u}"}
    hdr_adm = {"Authorization": f"Bearer {tok_adm}"}

    # Tạo bài viết cho user sắp xóa
    p_res = await client.post(
        "/api/v1/posts",
        headers=hdr_u,
        json={"post_type": "TEXT", "caption": "Bài viết sẽ bị xóa khi xóa tài khoản"},
    )
    assert p_res.status_code == 201
    post_id = uuid.UUID(p_res.json()["data"]["id"])

    # 1. Deactivate -> login bị chặn ACCOUNT_DEACTIVATED -> reactivate khôi phục
    deact = await client.post(
        "/api/v1/users/me/deactivation",
        headers=hdr_u,
        json={"password": "StrongPass123"},
    )
    assert deact.status_code == 200
    blocked_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "p14_del_user", "password": "StrongPass123"},
    )
    assert blocked_login.status_code == 403
    assert blocked_login.json()["error"]["code"] == "ACCOUNT_DEACTIVATED"

    react = await client.post(
        "/api/v1/auth/reactivate",
        json={"email_or_username": "p14_del_user", "password": "StrongPass123"},
    )
    assert react.status_code == 200
    tok_u2 = react.json()["data"]["access_token"]
    hdr_u2 = {"Authorization": f"Bearer {tok_u2}"}

    # 2. Request deletion + Cancel during grace period
    del_req = await client.post(
        "/api/v1/users/me/deletion",
        headers=hdr_u2,
        json={"password": "StrongPass123", "confirmation": "XOA TAI KHOAN", "reason": "Test grace"},
    )
    assert del_req.status_code == 200
    assert del_req.json()["data"]["status"] == "GRACE_PERIOD"
    cancel_req = await client.post("/api/v1/users/me/deletion/cancel", headers=hdr_u2)
    assert cancel_req.status_code == 200
    assert cancel_req.json()["data"]["status"] == "CANCELLED"

    # 3. Execute permanent deletion immediately -> multi-subsystem jobs & legal audit preserved
    del_exec = await client.post(
        "/api/v1/users/me/deletion",
        headers=hdr_u2,
        json={
            "password": "StrongPass123",
            "confirmation": "XOA TAI KHOAN",
            "execute_immediately": True,
        },
    )
    assert del_exec.status_code == 200, del_exec.text
    del_data = del_exec.json()["data"]
    assert del_data["status"] == "COMPLETED"
    subsystems = {j["subsystem"] for j in del_data["jobs"]}
    assert {
        "MEDIA_STORAGE",
        "SOCIAL_FEED",
        "MESSAGING",
        "NOTIFICATIONS",
        "AI_SEARCH_DISCOVERY",
        "TRUST_SAFETY_LEGAL_HOLD",
        "USER_AUTH",
    }.issubset(subsystems)

    # Tài khoản bị xóa không thể đăng nhập lại và bài viết đã bị ẩn danh/xóa
    post_row = (await db_session.execute(select(Post).where(Post.id == post_id))).scalar_one()
    assert post_row.status == "DELETED" and post_row.deleted_at is not None
    dead_login = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "p14_del_user", "password": "StrongPass123"},
    )
    assert dead_login.status_code in (401, 403)

    # Privacy Audit Log vẫn được bảo tồn
    logs_count = len(
        (
            await db_session.execute(
                select(PrivacyAuditLog).where(
                    PrivacyAuditLog.action == "ACCOUNT_DELETION_COMPLETED"
                )
            )
        )
        .scalars()
        .all()
    )
    assert logs_count >= 1

    # 4. Data Retention cleanup endpoint (RBAC admin-only + cleanup expired export)
    expired_exp = await client.post("/api/v1/users/me/data-export", headers=hdr_adm, json={})
    exp_row_id = uuid.UUID(expired_exp.json()["data"]["id"])
    exp_row = (
        await db_session.execute(
            select(DataExportRequest).where(DataExportRequest.id == exp_row_id)
        )
    ).scalar_one()
    exp_row.expires_at = datetime.now(UTC) - timedelta(hours=2)
    await db_session.commit()

    # Thường dân gọi admin cleanup -> 403
    non_adm_tok, _, _ = await _register_verified(
        client, email="p14norm@vyro.test", username="p14_norm", display_name="P14 Norm"
    )
    forbidden_clean = await client.post(
        "/api/v1/admin/retention/cleanup",
        headers={"Authorization": f"Bearer {non_adm_tok}"},
    )
    assert forbidden_clean.status_code == 403

    clean_res = await client.post("/api/v1/admin/retention/cleanup", headers=hdr_adm)
    assert clean_res.status_code == 200, clean_res.text
    assert clean_res.json()["data"]["expired_exports_cleaned"] >= 1
    refreshed_exp = (
        await db_session.execute(
            select(DataExportRequest).where(DataExportRequest.id == exp_row_id)
        )
    ).scalar_one()
    assert refreshed_exp.status == "EXPIRED"
    _ = StorageAdapter()


@pytest.mark.asyncio
async def test_mutual_following_privacy_oauth_state_and_idor_boundaries(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    tok_a, _, uid_a = await _register_verified(
        client, email="p14mutA@vyro.test", username="p14_mut_a", display_name="P14 Mut A"
    )
    tok_b, _, uid_b = await _register_verified(
        client, email="p14mutB@vyro.test", username="p14_mut_b", display_name="P14 Mut B"
    )
    hdr_a = {"Authorization": f"Bearer {tok_a}"}
    hdr_b = {"Authorization": f"Bearer {tok_b}"}

    # OAuth JWT confusion guard: access token đưa vào state phải bị từ chối INVALID_OAUTH_STATE
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "test-client-secret")
    get_settings.cache_clear()
    try:
        bad_oauth = await client.post(
            "/api/v1/auth/oauth/google/callback",
            json={"code": "dummy", "state": tok_a, "code_verifier": "verifier123"},
        )
        assert bad_oauth.status_code == 422, bad_oauth.text
        assert bad_oauth.json()["error"]["code"] == "INVALID_OAUTH_STATE"
    finally:
        monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
        monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
        get_settings.cache_clear()

    # Alice đặt MUTUAL cho comment/mention/group & tắt show_following_list
    await client.patch(
        "/api/v1/users/me/privacy",
        headers=hdr_a,
        json={
            "who_can_comment": "MUTUAL",
            "who_can_mention": "FOLLOWING",
            "who_can_add_to_group": "MUTUAL",
            "show_following_list": False,
        },
    )
    post_a = await client.post(
        "/api/v1/posts",
        headers=hdr_a,
        json={"post_type": "TEXT", "caption": "Bài viết kiểm tra MUTUAL"},
    )
    post_id = post_a.json()["data"]["id"]

    # Bob mới follow 1 chiều -> chưa MUTUAL nên không comment/group/xem following được
    await client.post(f"/api/v1/users/{uid_a}/follow", headers=hdr_b)
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=hdr_b,
            json={"content": "Bình luận thử"},
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/conversations",
            headers=hdr_b,
            json={"conv_type": "GROUP", "title": "Mutual Grp", "participant_ids": [str(uid_a)]},
        )
    ).status_code == 403
    assert (await client.get(f"/api/v1/users/{uid_a}/following", headers=hdr_b)).status_code == 403

    # Alice follow lại Bob -> thành MUTUAL + FOLLOWING -> mọi quyền mở khóa
    await client.post(f"/api/v1/users/{uid_b}/follow", headers=hdr_a)
    ok_cmt = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=hdr_b,
        json={"content": "Chào @p14_mut_a giờ đã mutual!"},
    )
    assert ok_cmt.status_code == 201, ok_cmt.text
    ok_grp = await client.post(
        "/api/v1/conversations",
        headers=hdr_b,
        json={"conv_type": "GROUP", "title": "Mutual Grp OK", "participant_ids": [str(uid_a)]},
    )
    assert ok_grp.status_code == 201, ok_grp.text

    # IDOR check: Bob không thể xóa export hay thu hồi session của Alice
    exp_a = await client.post("/api/v1/users/me/data-export", headers=hdr_a, json={})
    exp_a_id = exp_a.json()["data"]["id"]
    assert (
        await client.delete(f"/api/v1/users/me/data-export/{exp_a_id}", headers=hdr_b)
    ).status_code == 403

    sess_a = (await client.get("/api/v1/users/me/sessions", headers=hdr_a)).json()["data"][0]["id"]
    rev_b = await client.delete(f"/api/v1/users/me/sessions/{sess_a}", headers=hdr_b)
    assert rev_b.status_code in (403, 404)
    assert (await client.get("/api/v1/users/me/privacy", headers=hdr_a)).status_code == 200


@pytest.mark.asyncio
async def test_mfa_regen_reactivation_guard_and_due_retention_deletion(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    from modules.privacy_security.models import AccountDeletionRequest
    from modules.users_auth.models import User

    tok, _, uid = await _register_verified(
        client, email="p14deep@vyro.test", username="p14_deep", display_name="P14 Deep"
    )
    hdr = {"Authorization": f"Bearer {tok}"}

    # Bật MFA & regenerate recovery codes
    setup = await client.post(
        "/api/v1/users/me/mfa/setup", headers=hdr, json={"password": "StrongPass123"}
    )
    secret = setup.json()["data"]["secret"]
    ver = await client.post(
        "/api/v1/users/me/mfa/verify",
        headers=hdr,
        json={"code": generate_totp_code(secret)},
    )
    old_codes = ver.json()["data"]["recovery_codes"]

    regen = await client.post(
        "/api/v1/users/me/mfa/recovery-codes/regenerate",
        headers=hdr,
        json={"password": "StrongPass123", "code": generate_totp_code(secret)},
    )
    assert regen.status_code == 200
    new_codes = regen.json()["data"]["recovery_codes"]
    assert new_codes != old_codes

    # Mã cũ chưa dùng cũng bị vô hiệu hóa khi login challenge; sai mã ghi MFA_CHALLENGE_FAILED
    chal = await client.post(
        "/api/v1/auth/login",
        json={"identifier": "p14_deep", "password": "StrongPass123"},
    )
    ctok = chal.json()["error"]["details"]["challenge_token"]
    bad_old = await client.post(
        "/api/v1/auth/mfa/verify",
        json={"challenge_token": ctok, "code": old_codes[0]},
    )
    assert bad_old.status_code == 401
    evs = (await client.get("/api/v1/users/me/security-events", headers=hdr)).json()["data"]
    assert any(e["event_type"] == "MFA_CHALLENGE_FAILED" for e in evs)

    # Deactivate khi có MFA -> reactivate thiếu MFA bị 403 MFA_REQUIRED, đủ TOTP thành công
    assert (
        await client.post(
            "/api/v1/users/me/deactivation",
            headers=hdr,
            json={"password": "StrongPass123"},
        )
    ).status_code == 200
    no_mfa_react = await client.post(
        "/api/v1/auth/reactivate",
        json={"email_or_username": "p14_deep", "password": "StrongPass123"},
    )
    assert no_mfa_react.status_code == 403
    assert no_mfa_react.json()["error"]["code"] == "MFA_REQUIRED"

    ok_react = await client.post(
        "/api/v1/auth/reactivate",
        json={
            "email_or_username": "p14_deep",
            "password": "StrongPass123",
            "mfa_code": generate_totp_code(secret),
        },
    )
    assert ok_react.status_code == 200
    hdr2 = {"Authorization": f"Bearer {ok_react.json()['data']['access_token']}"}

    # SUSPENDED account không thể lách bằng self-deactivation
    u_row = (await db_session.execute(select(User).where(User.id == uid))).scalar_one()
    u_row.status = "SUSPENDED"
    await db_session.commit()
    susp_deact = await client.post(
        "/api/v1/users/me/deactivation",
        headers=hdr2,
        json={"password": "StrongPass123"},
    )
    assert susp_deact.status_code == 403
    u_row.status = "ACTIVE"
    await db_session.commit()

    # Due AccountDeletionRequest quá grace period tự động chạy qua /admin/retention/cleanup
    del_req = await client.post(
        "/api/v1/users/me/deletion",
        headers=hdr2,
        json={"password": "StrongPass123", "confirmation": "XOA TAI KHOAN"},
    )
    assert del_req.status_code == 200
    del_id = uuid.UUID(del_req.json()["data"]["id"])
    del_row = (
        await db_session.execute(
            select(AccountDeletionRequest).where(AccountDeletionRequest.id == del_id)
        )
    ).scalar_one()
    del_row.grace_period_ends_at = datetime.now(UTC) - timedelta(hours=1)
    await db_session.commit()

    tok_adm, _, uid_adm = await _register_verified(
        client, email="p14adm2@vyro.test", username="p14_adm2", display_name="P14 Adm2"
    )
    adm_row = (await db_session.execute(select(User).where(User.id == uid_adm))).scalar_one()
    adm_row.role = "ADMIN"
    await db_session.commit()
    hdr_adm = {"Authorization": f"Bearer {tok_adm}"}

    # RBAC kiểm tra /admin/privacy/audit-logs
    assert (await client.get("/api/v1/admin/privacy/audit-logs", headers=hdr2)).status_code == 403
    cleanup = await client.post("/api/v1/admin/retention/cleanup", headers=hdr_adm)
    assert cleanup.status_code == 200
    assert cleanup.json()["data"]["due_deletions_processed"] >= 1

    await db_session.refresh(u_row)
    assert u_row.status == "DELETED"
    adm_logs = await client.get("/api/v1/admin/privacy/audit-logs", headers=hdr_adm)
    assert adm_logs.status_code == 200
    assert any(row["action"] == "ACCOUNT_DELETION_COMPLETED" for row in adm_logs.json()["data"])
