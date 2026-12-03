import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.email_sender import email_sender
from modules.ai_studio.providers import ProviderResponse
from modules.social_feed.models import Post
from modules.trust_safety.ai_moderation import HybridModerationService
from modules.trust_safety.models import ModerationAuditLog, SpamEvent, UserSuspension
from modules.users_auth.models import User


async def _register_verified(
    client: AsyncClient,
    *,
    email: str,
    username: str,
    display_name: str,
    role: str = "USER",
    db_session: AsyncSession | None = None,
) -> tuple[str, uuid.UUID]:
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": "StrongPass123!",
        },
    )
    assert reg.status_code == 201
    uid = uuid.UUID(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200
    if role != "USER" and db_session is not None:
        user_row = (await db_session.execute(select(User).where(User.id == uid))).scalar_one()
        user_row.role = role
        await db_session.commit()
    login = await client.post(
        "/api/v1/auth/login", json={"identifier": email, "password": "StrongPass123!"}
    )
    assert login.status_code == 200
    return str(login.json()["data"]["access_token"]), uid


@pytest.mark.asyncio
async def test_block_mute_restrict_and_privacy_isolation(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_a, uid_a = await _register_verified(
        client, email="p12_a@vyro.social", username="p12_alice", display_name="Alice Safety"
    )
    tok_b, uid_b = await _register_verified(
        client, email="p12_b@vyro.social", username="p12_bob", display_name="Bob Safety"
    )
    tok_c, _ = await _register_verified(
        client, email="p12_c@vyro.social", username="p12_charlie", display_name="Charlie Viewer"
    )

    # Bob tạo bài viết công khai
    p_b = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"post_type": "TEXT", "caption": "Bài viết từ Bob cho feed test #safety"},
    )
    assert p_b.status_code == 201
    post_b_id = p_b.json()["data"]["id"]

    # Alice không thể tự mute / tự restrict chính mình
    self_mute = await client.post(
        f"/api/v1/users/{uid_a}/mute",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert self_mute.status_code == 422
    self_restrict = await client.post(
        f"/api/v1/users/{uid_a}/restrict",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert self_restrict.status_code == 422

    # Alice mute Bob -> ẩn bài của Bob trên feed nhưng không gửi thông báo cho Bob
    m_res = await client.post(
        f"/api/v1/users/{uid_b}/mute",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"mute_posts": True, "mute_stories": True, "mute_notifications": True},
    )
    assert m_res.status_code == 200 and m_res.json()["data"]["muted"] is True

    muted_list = await client.get(
        "/api/v1/users/me/muted", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert muted_list.status_code == 200
    assert any(item["id"] == str(uid_b) for item in muted_list.json()["data"])

    feed_a = await client.get("/api/v1/feed/for-you", headers={"Authorization": f"Bearer {tok_a}"})
    assert feed_a.status_code == 200
    assert all(p["id"] != post_b_id for p in feed_a.json()["data"])

    bob_notifs = await client.get(
        "/api/v1/notifications", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert bob_notifs.status_code == 200
    assert bob_notifs.json()["data"]["items"] == []

    # Alice unmute Bob -> danh sách muted rỗng
    unm = await client.delete(
        f"/api/v1/users/{uid_b}/mute", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert unm.status_code == 200 and unm.json()["data"]["muted"] is False

    # Alice tạo bài viết và restrict Bob
    p_a = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"post_type": "TEXT", "caption": "Bài viết kiểm thử restrict"},
    )
    post_a_id = p_a.json()["data"]["id"]

    r_res = await client.post(
        f"/api/v1/users/{uid_b}/restrict",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"restrict_comments": True, "restrict_messages": True, "restrict_interactions": True},
    )
    assert r_res.status_code == 200 and r_res.json()["data"]["restricted"] is True

    rel = await client.get(
        f"/api/v1/users/{uid_b}/safety-status", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert rel.status_code == 200
    assert rel.json()["data"]["is_restricted"] is True

    # Bob bình luận vào bài Alice -> PENDING_APPROVAL (Charlie không thấy, Alice & Bob thấy)
    c_b = await client.post(
        f"/api/v1/posts/{post_a_id}/comments",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"content": "Bình luận từ người bị restrict"},
    )
    assert c_b.status_code == 201
    comment_b_id = c_b.json()["data"]["id"]

    list_charlie = await client.get(
        f"/api/v1/posts/{post_a_id}/comments", headers={"Authorization": f"Bearer {tok_c}"}
    )
    assert all(c["id"] != comment_b_id for c in list_charlie.json()["data"])

    list_alice = await client.get(
        f"/api/v1/posts/{post_a_id}/comments", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert any(c["id"] == comment_b_id for c in list_alice.json()["data"])

    # Bob bị restrict không thể mở DM trực tiếp tới Alice
    dm_restricted = await client.post(
        "/api/v1/conversations",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"conv_type": "DIRECT", "participant_ids": [str(uid_a)]},
    )
    assert dm_restricted.status_code == 403

    # Gỡ restrict rồi test Block & Unblock
    unr = await client.delete(
        f"/api/v1/users/{uid_b}/restrict", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert unr.status_code == 200 and unr.json()["data"]["restricted"] is False

    blk = await client.post(
        f"/api/v1/users/{uid_b}/block", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert blk.status_code == 200 and blk.json()["data"]["blocked"] is True
    follow_blocked = await client.post(
        f"/api/v1/users/{uid_a}/follow", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert follow_blocked.status_code == 403
    unblk = await client.delete(
        f"/api/v1/users/{uid_b}/block", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert unblk.status_code == 200 and unblk.json()["data"]["blocked"] is False


@pytest.mark.asyncio
async def test_reporting_evidence_acl_duplicate_and_moderator_rbac(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_reporter, _ = await _register_verified(
        client, email="p12_rep1@vyro.social", username="p12_rep1", display_name="Reporter 1"
    )
    tok_reporter2, _ = await _register_verified(
        client, email="p12_rep2@vyro.social", username="p12_rep2", display_name="Reporter 2"
    )
    tok_target, uid_target = await _register_verified(
        client, email="p12_targ@vyro.social", username="p12_target", display_name="Target User"
    )
    tok_mod, _ = await _register_verified(
        client,
        email="p12_mod@vyro.social",
        username="p12_mod",
        display_name="Moderator One",
        role="MODERATOR",
        db_session=db_session,
    )

    post_res = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_target}"},
        json={"post_type": "TEXT", "caption": "Nội dung nghi ngờ lừa đảo #scam"},
    )
    post_id = post_res.json()["data"]["id"]

    # Báo cáo bài viết -> thành công
    rep1 = await client.post(
        "/api/v1/reports",
        headers={"Authorization": f"Bearer {tok_reporter}"},
        json={
            "target_type": "POST",
            "target_id": post_id,
            "category": "SCAM",
            "description": "Bài viết có dấu hiệu lừa đảo",
        },
    )
    assert rep1.status_code == 201
    report_id = rep1.json()["data"]["id"]
    assert rep1.json()["data"]["priority"] == "HIGH"

    # Cùng người dùng gửi báo cáo trùng -> 409 Conflict
    dup = await client.post(
        "/api/v1/reports",
        headers={"Authorization": f"Bearer {tok_reporter}"},
        json={"target_type": "POST", "target_id": post_id, "category": "SCAM"},
    )
    assert dup.status_code == 409

    # Người khác báo cáo cùng đối tượng -> tăng duplicate_count ở báo cáo chính
    rep2 = await client.post(
        "/api/v1/reports",
        headers={"Authorization": f"Bearer {tok_reporter2}"},
        json={"target_type": "POST", "target_id": post_id, "category": "FRAUD"},
    )
    assert rep2.status_code == 201

    # Báo cáo user & comment
    rep_user = await client.post(
        "/api/v1/reports",
        headers={"Authorization": f"Bearer {tok_reporter}"},
        json={"target_type": "USER", "target_id": str(uid_target), "category": "IMPERSONATION"},
    )
    assert rep_user.status_code == 201

    # User thường bị chặn truy cập queue admin và evidence
    assert (
        await client.get(
            "/api/v1/admin/moderation/reports",
            headers={"Authorization": f"Bearer {tok_reporter}"},
        )
    ).status_code == 403
    assert (
        await client.get(
            f"/api/v1/admin/reports/{report_id}",
            headers={"Authorization": f"Bearer {tok_target}"},
        )
    ).status_code == 403

    # Moderator xem chi tiết report & lấy signed evidence URL, nhưng user thường bị chặn 403
    detail = await client.get(
        f"/api/v1/admin/reports/{report_id}",
        headers={"Authorization": f"Bearer {tok_mod}"},
    )
    assert detail.status_code == 200
    detail_data = detail.json()["data"]
    assert detail_data["duplicate_count"] == 2
    assert len(detail_data["evidence"]) >= 1
    signed_url = detail_data["evidence"][0]["signed_url"]

    assert (
        await client.get(signed_url, headers={"Authorization": f"Bearer {tok_target}"})
    ).status_code == 403
    assert (
        await client.get(signed_url, headers={"Authorization": f"Bearer {tok_mod}"})
    ).status_code == 200

    # Moderator không được ban vĩnh viễn -> 403 ADMIN_REQUIRED
    perm_ban = await client.post(
        f"/api/v1/admin/reports/{report_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod}"},
        json={"decision": "SUSPEND_PERMANENT", "note": "Thử ban vĩnh viễn"},
    )
    assert perm_ban.status_code == 403

    # Moderator gỡ bài viết -> thành công
    rm_res = await client.post(
        f"/api/v1/admin/reports/{report_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod}"},
        json={
            "decision": "REMOVE_CONTENT",
            "note": "Vi phạm lừa đảo",
            "internal_note": "Ghi chú nội bộ chỉ moderator xem",
        },
    )
    assert rm_res.status_code == 200
    assert rm_res.json()["data"]["status"] == "ACTION_TAKEN"

    # Kiểm tra /reports/me không rò rỉ internal_notes
    my_reps = await client.get(
        "/api/v1/reports/me", headers={"Authorization": f"Bearer {tok_reporter}"}
    )
    assert my_reps.status_code == 200
    assert "internal_notes" not in my_reps.json()["data"][0]


@pytest.mark.asyncio
async def test_moderation_pipeline_ai_timeout_fallback_anti_spam_and_copyright(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_u, uid_u = await _register_verified(
        client, email="p12_sp@vyro.social", username="p12_spam", display_name="User SpamTest"
    )
    tok_mod, _ = await _register_verified(
        client,
        email="p12_mod2@vyro.social",
        username="p12_mod2",
        display_name="Mod Two",
        role="MODERATOR",
        db_session=db_session,
    )

    # 1. Educational/news context không bị đánh nhầm HIGH
    edu = await HybridModerationService(db_session, actor_id=str(uid_u)).analyze_text(
        "Bản tin giáo dục và cảnh báo lừa đảo chuyển khoản nhận thưởng trên mạng", use_ai=False
    )
    assert edu.decision == "ALLOW"

    # 2. AI timeout -> fallback_used=True và route sang NEEDS_REVIEW nếu có tín hiệu rule
    class TimeoutAdapter:
        def is_configured(self) -> bool:
            return True

        async def generate(self, req: object) -> ProviderResponse:
            raise TimeoutError("Simulated timeout")

    with (
        patch(
            "modules.trust_safety.ai_moderation.resolve_default_provider_and_model",
            return_value=("gemini", "gemini-2.0-flash"),
        ),
        patch.dict(
            "modules.trust_safety.ai_moderation.PROVIDER_ADAPTERS",
            {"gemini": TimeoutAdapter()},
        ),
    ):
        fb = await HybridModerationService(db_session, actor_id=str(uid_u)).analyze_text(
            "nạp 100k nhận gấp 500k chuyển khoản nhận thưởng", use_ai=True
        )
        assert fb.fallback_used is True
        assert fb.decision == "NEEDS_REVIEW"

    # 3. Anti-spam: lặp hashtag/link + duplicate content ghi nhận SpamEvent
    spam_caption = (
        "Khuyến mãi https://a.test https://b.test https://c.test "
        "#t1 #t2 #t3 #t4 #t5 #t6 #t7 #t8 #t9 #t10 #t11"
    )
    sp_post = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_u}"},
        json={"post_type": "TEXT", "caption": spam_caption},
    )
    assert sp_post.status_code == 201
    spam_rows = (
        (await db_session.execute(select(SpamEvent).where(SpamEvent.user_id == uid_u)))
        .scalars()
        .all()
    )
    assert len(spam_rows) >= 2
    # Tài khoản KHÔNG bị khóa tự động chỉ từ sự kiện spam
    u_row = (await db_session.execute(select(User).where(User.id == uid_u))).scalar_one()
    assert u_row.status == "ACTIVE"

    # 4. Copyright complaint không tự xóa bài nếu chưa được moderator xác minh
    clean_post = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_u}"},
        json={"post_type": "TEXT", "caption": "Video âm nhạc gốc #music"},
    )
    target_pid = clean_post.json()["data"]["id"]
    cp = await client.post(
        "/api/v1/copyright/complaints",
        headers={"Authorization": f"Bearer {tok_mod}"},
        json={
            "target_type": "POST",
            "target_id": target_pid,
            "content_url": f"https://vyro.social/post/{target_pid}",
            "work_title": "Original Track",
            "ownership_statement": "Tôi là tác giả bản ghi âm gốc năm 2026.",
        },
    )
    assert cp.status_code == 201
    comp_id = cp.json()["data"]["id"]
    assert (await client.get(f"/api/v1/posts/{target_pid}")).status_code == 200

    # Sau khi moderator xác minh TAKEN_DOWN -> bài bị gỡ; RESTORED -> bài phục hồi
    td = await client.post(
        f"/api/v1/admin/copyright/complaints/{comp_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod}"},
        json={"decision": "TAKEN_DOWN", "note": "Đã xác minh giấy chứng nhận bản quyền"},
    )
    assert td.status_code == 200
    assert (await client.get(f"/api/v1/posts/{target_pid}")).status_code == 404

    rst = await client.post(
        f"/api/v1/admin/copyright/complaints/{comp_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod}"},
        json={"decision": "RESTORED", "note": "Đã đạt thỏa thuận sử dụng"},
    )
    assert rst.status_code == 200
    assert (await client.get(f"/api/v1/posts/{target_pid}")).status_code == 200


@pytest.mark.asyncio
async def test_enforcement_expiration_appeals_and_audit_integrity(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_u, uid_u = await _register_verified(
        client, email="p12_app@vyro.social", username="p12_app_user", display_name="Appeal User"
    )
    tok_mod1, _ = await _register_verified(
        client,
        email="p12_m1@vyro.social",
        username="p12_mod_one",
        display_name="Mod 1",
        role="MODERATOR",
        db_session=db_session,
    )
    tok_mod2, _ = await _register_verified(
        client,
        email="p12_m2@vyro.social",
        username="p12_mod_two",
        display_name="Mod 2",
        role="MODERATOR",
        db_session=db_session,
    )

    p_res = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_u}"},
        json={"post_type": "TEXT", "caption": "Bài viết sẽ bị tạm gỡ rồi khôi phục"},
    )
    post_id = p_res.json()["data"]["id"]

    # 1. Hạn chế bình luận chặn POST comment
    c_rest = await client.post(
        f"/api/v1/admin/users/{uid_u}/restrictions",
        headers={"Authorization": f"Bearer {tok_mod1}"},
        json={
            "enforcement_level": "COMMENT_RESTRICTION",
            "reason": "Spam bình luận liên tục",
            "duration_hours": 24,
        },
    )
    assert c_rest.status_code == 200

    blocked_comment = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers={"Authorization": f"Bearer {tok_u}"},
        json={"content": "Bình luận khi đang bị hạn chế"},
    )
    assert blocked_comment.status_code == 403

    # 2. Report & gỡ bài do Mod 1 xử lý -> tạo violation cho Appeal User
    rep = await client.post(
        "/api/v1/reports",
        headers={"Authorization": f"Bearer {tok_mod2}"},
        json={"target_type": "POST", "target_id": post_id, "category": "SPAM"},
    )
    report_id = rep.json()["data"]["id"]
    dec = await client.post(
        f"/api/v1/admin/reports/{report_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod1}"},
        json={"decision": "REMOVE_CONTENT", "note": "Gỡ tạm thời"},
    )
    assert dec.status_code == 200
    assert (await client.get(f"/api/v1/posts/{post_id}")).status_code == 404

    # Lấy danh sách violation của User
    st = await client.get(
        "/api/v1/users/me/account-safety-status",
        headers={"Authorization": f"Bearer {tok_u}"},
    )
    assert st.status_code == 200
    content_viols = [
        v
        for v in st.json()["data"]["violation_history"]
        if v["enforcement_level"] == "CONTENT_REMOVAL"
    ]
    assert len(content_viols) == 1
    viol_id = content_viols[0]["id"]

    # 3. User gửi Appeal
    ap = await client.post(
        "/api/v1/appeals",
        headers={"Authorization": f"Bearer {tok_u}"},
        json={
            "violation_id": viol_id,
            "reason_code": "FALSE_POSITIVE",
            "explanation": "Đây chỉ là bài viết thử nghiệm hợp lệ, không phải spam.",
        },
    )
    assert ap.status_code == 201
    appeal_id = ap.json()["data"]["id"]

    # Mod 1 (người ra quyết định gốc) bị chặn tự duyệt appeal -> 403
    self_rev = await client.post(
        f"/api/v1/admin/appeals/{appeal_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod1}"},
        json={"decision": "REJECTED", "decision_note": "Tự bác bỏ"},
    )
    assert self_rev.status_code == 403

    # Mod 2 độc lập duyệt APPROVED -> bài viết được khôi phục
    ind_rev = await client.post(
        f"/api/v1/admin/appeals/{appeal_id}/decision",
        headers={"Authorization": f"Bearer {tok_mod2}"},
        json={
            "decision": "APPROVED",
            "decision_note": "Đồng ý khôi phục sau khi kiểm tra lại.",
            "restore_target": True,
            "restore_account": True,
        },
    )
    assert ind_rev.status_code == 200
    assert ind_rev.json()["data"]["reviews"][0]["restored_target"] is True
    assert (await client.get(f"/api/v1/posts/{post_id}")).status_code == 200

    # 4. Kiểm tra Temporary Suspension & tự động hết hạn (expiration)
    susp = await client.post(
        f"/api/v1/admin/users/{uid_u}/suspensions",
        headers={"Authorization": f"Bearer {tok_mod1}"},
        json={"suspension_type": "TEMPORARY", "duration_days": 1, "reason": "Tạm khóa test"},
    )
    assert susp.status_code == 200
    assert susp.json()["data"]["status"] == "SUSPENDED"

    # Đang SUSPENDED bị chặn 403 khi gọi API
    denied = await client.get(
        "/api/v1/users/me/violations", headers={"Authorization": f"Bearer {tok_u}"}
    )
    assert denied.status_code == 403

    # Giả lập thời gian hết hạn trong DB -> lần request kế tiếp tự động khôi phục ACTIVE
    past = datetime.now(UTC) - timedelta(minutes=5)
    u_row = (await db_session.execute(select(User).where(User.id == uid_u))).scalar_one()
    u_row.suspended_until = past
    susp_row = (
        await db_session.execute(
            select(UserSuspension).where(
                UserSuspension.user_id == uid_u, UserSuspension.status == "ACTIVE"
            )
        )
    ).scalar_one()
    susp_row.ends_at = past
    await db_session.commit()

    restored_res = await client.get(
        "/api/v1/users/me/violations", headers={"Authorization": f"Bearer {tok_u}"}
    )
    assert restored_res.status_code == 200

    # 5. Kiểm tra ModerationAuditLog bất biến đã ghi nhận
    audit_count = len((await db_session.execute(select(ModerationAuditLog))).scalars().all())
    assert audit_count >= 4

    # Không có endpoint PATCH/DELETE sửa audit log
    bad_audit_del = await client.delete(
        "/api/v1/admin/moderation/audit-logs", headers={"Authorization": f"Bearer {tok_mod1}"}
    )
    assert bad_audit_del.status_code in (404, 405)

    # Xác nhận post đã phục hồi tồn tại trong DB
    post_db = (
        await db_session.execute(select(Post).where(Post.id == uuid.UUID(post_id)))
    ).scalar_one()
    assert post_db.moderation_status == "APPROVED" and post_db.deleted_at is None
