import io
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from modules.media_pipeline.models import MediaAsset
from modules.media_pipeline.processor import process_media_asset
from modules.users_auth.models import User


def _make_test_png_bytes(width: int = 32, height: int = 32) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), color=(109, 93, 251))
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _register_and_verify(
    client: AsyncClient,
    *,
    email: str,
    username: str,
    display_name: str,
    password: str = "StrongPass123",
) -> tuple[str, str, uuid.UUID]:
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": password,
        },
    )
    assert reg.status_code == 201, reg.text
    user_id = uuid.UUID(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None

    ver = await client.post(
        "/api/v1/auth/verify-email",
        json={"email": email, "token": otp},
    )
    assert ver.status_code == 200, ver.text
    data = ver.json()["data"]
    return str(data["access_token"]), str(data["refresh_token"]), user_id


async def test_auth_lifecycle_and_token_reuse_detection(client: AsyncClient) -> None:
    access1, refresh1, _ = await _register_and_verify(
        client,
        email="alice@vyro.social",
        username="alice_dev",
        display_name="Alice",
    )
    assert access1

    # Refresh rotation hợp lệ
    ref_ok = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert ref_ok.status_code == 200
    refresh2 = ref_ok.json()["data"]["refresh_token"]
    assert refresh2 != refresh1

    # Gửi lại refresh1 (reuse attack) -> thu hồi cả family và từ chối
    reuse_res = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh1})
    assert reuse_res.status_code == 401
    assert reuse_res.json()["error"]["code"] == "TOKEN_REUSE_DETECTED"

    # refresh2 cũng phải bị thu hồi theo family
    ref2_after = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh2})
    assert ref2_after.status_code == 401


async def test_follow_private_account_and_block_removes_relations(client: AsyncClient) -> None:
    token_a, _, id_a = await _register_and_verify(
        client, email="a@vyro.social", username="user_alpha", display_name="Alpha"
    )
    token_b, _, id_b = await _register_and_verify(
        client, email="b@vyro.social", username="user_beta", display_name="Beta"
    )

    # B bật tài khoản riêng tư
    priv = await client.patch(
        "/api/v1/users/me/privacy",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"is_private_account": True},
    )
    assert priv.status_code == 200

    # A follow B -> trạng thái PENDING
    fol = await client.post(
        f"/api/v1/users/{id_b}/follow",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert fol.status_code == 200
    assert fol.json()["data"]["following_status"] == "PENDING"

    # B duyệt yêu cầu của A -> ACCEPTED
    app_res = await client.post(
        f"/api/v1/users/me/follow-requests/{id_a}/approve",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert app_res.status_code == 200

    prof_b = await client.get(
        "/api/v1/users/user_beta",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert prof_b.json()["data"]["following_status"] == "ACCEPTED"
    assert prof_b.json()["data"]["followers_count"] == 1

    # B chặn A -> tự động hủy follow & ẩn hồ sơ
    blk = await client.post(
        f"/api/v1/users/{id_a}/block",
        headers={"Authorization": f"Bearer {token_b}"},
    )
    assert blk.status_code == 200

    blocked_view = await client.get(
        "/api/v1/users/user_beta",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert blocked_view.status_code == 403


async def test_chunk_upload_resume_magic_bytes_and_post_feed_flow(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    try:
        token_a, _, _ = await _register_and_verify(
            client, email="creator@vyro.social", username="creator_one", display_name="Creator One"
        )
        token_b, _, _ = await _register_and_verify(
            client, email="viewer@vyro.social", username="viewer_one", display_name="Viewer One"
        )

        # 1. Test file giả mạo HTML đội lốt .jpg -> phải bị từ chối khi xử lý
        fake_bytes = b"<html><script>alert(1)</script></html>"
        init_fake = await client.post(
            "/api/v1/media/uploads/init",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "evil.jpg",
                "declared_mime": "image/jpeg",
                "size_bytes": len(fake_bytes),
            },
        )
        assert init_fake.status_code == 201
        fake_id = uuid.UUID(init_fake.json()["data"]["media_id"])
        put_fake = await client.put(
            f"/api/v1/media/uploads/{fake_id}/chunks/1",
            headers={"Authorization": f"Bearer {token_a}"},
            content=fake_bytes,
        )
        assert put_fake.status_code == 200
        comp_fake = await client.post(
            f"/api/v1/media/uploads/{fake_id}/complete",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"parts": [{"part_number": 1, "etag": put_fake.json()["data"]["etag"]}]},
        )
        assert comp_fake.status_code == 202
        await process_media_asset(db_session, fake_id)
        st_fake = await client.get(
            f"/api/v1/media/{fake_id}/status",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert st_fake.json()["data"]["status"] == "REJECTED"

        # 2. Test ảnh PNG thật + chunk upload + resume check
        png_bytes = _make_test_png_bytes(64, 64)
        init_ok = await client.post(
            "/api/v1/media/uploads/init",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "media_kind": "IMAGE",
                "filename": "photo.png",
                "declared_mime": "image/png",
                "size_bytes": len(png_bytes),
            },
        )
        assert init_ok.status_code == 201
        media_id = uuid.UUID(init_ok.json()["data"]["media_id"])

        # Kiểm tra resume trước khi gửi chunk -> thiếu part 1
        res_before = await client.get(
            f"/api/v1/media/uploads/{media_id}/resume",
            headers={"Authorization": f"Bearer {token_a}"},
        )
        assert res_before.json()["data"]["uploaded_parts"] == []
        assert len(res_before.json()["data"]["missing_part_urls"]) == 1

        put_ok = await client.put(
            f"/api/v1/media/uploads/{media_id}/chunks/1",
            headers={"Authorization": f"Bearer {token_a}"},
            content=png_bytes,
        )
        assert put_ok.status_code == 200
        await client.post(
            f"/api/v1/media/uploads/{media_id}/complete",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"parts": [{"part_number": 1, "etag": put_ok.json()["data"]["etag"]}]},
        )
        await process_media_asset(db_session, media_id)
        asset = (
            await db_session.execute(select(MediaAsset).where(MediaAsset.id == media_id))
        ).scalar_one()
        assert asset.status == "READY"
        assert asset.detected_mime == "image/png"
        assert asset.public_url is not None

        # 3. Đăng bài Ảnh kèm #hashtag
        post_res = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {token_a}"},
            json={
                "post_type": "IMAGE",
                "caption": "Góc làm việc mới #VyroStudio #Setup2026",
                "visibility": "PUBLIC",
                "allow_comments": True,
                "media_items": [{"media_id": str(media_id), "sort_order": 0}],
            },
        )
        assert post_res.status_code == 201
        post_id = post_res.json()["data"]["id"]
        assert "VyroStudio" in post_res.json()["data"]["hashtags"]

        # 4. Viewer B xem Feed For You, Like, Bookmark, Comment + Reply 2 cấp, Watch History
        feed = await client.get(
            "/api/v1/feed/for-you",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert feed.status_code == 200
        assert len(feed.json()["data"]) == 1

        # Like idempotent 2 lần
        await client.post(
            f"/api/v1/posts/{post_id}/like", headers={"Authorization": f"Bearer {token_b}"}
        )
        like2 = await client.post(
            f"/api/v1/posts/{post_id}/like", headers={"Authorization": f"Bearer {token_b}"}
        )
        assert like2.json()["data"]["count"] == 1

        c1 = await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers={"Authorization": f"Bearer {token_b}"},
            json={"content": "Góc setup đẹp quá!"},
        )
        assert c1.status_code == 201
        c1_id = c1.json()["data"]["id"]

        c2 = await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"content": "Cảm ơn bạn nhé!", "parent_comment_id": c1_id},
        )
        assert c2.status_code == 201
        assert c2.json()["data"]["parent_comment_id"] == c1_id

        # Search & Watch History
        sr = await client.get("/api/v1/search?q=VyroStudio")
        assert sr.status_code == 200
        assert len(sr.json()["data"]["posts"]) == 1
        assert len(sr.json()["data"]["hashtags"]) == 1

        we = await client.post(
            "/api/v1/feed/watch-events",
            headers={"Authorization": f"Bearer {token_b}"},
            json={
                "events": [
                    {"post_id": post_id, "watch_duration_ms": 5000, "source_feed": "FOR_YOU"}
                ]
            },
        )
        assert we.status_code == 202
        hist = await client.get(
            "/api/v1/users/me/watch-history",
            headers={"Authorization": f"Bearer {token_b}"},
        )
        assert len(hist.json()["data"]) == 1
    finally:
        get_settings.cache_clear()


async def test_admin_moderation_and_rbac(client: AsyncClient, db_session: AsyncSession) -> None:
    token_user, _, _ = await _register_and_verify(
        client, email="u1@vyro.social", username="normal_u1", display_name="User 1"
    )
    token_admin, _, admin_id = await _register_and_verify(
        client, email="adm@vyro.social", username="vyro_adm1", display_name="Admin"
    )
    # Nâng quyền admin trong DB test
    admin_row = (await db_session.execute(select(User).where(User.id == admin_id))).scalar_one()
    admin_row.role = "ADMIN"
    await db_session.commit()

    # User thường bị chặn 403 khi vào /admin/stats/overview
    denied = await client.get(
        "/api/v1/admin/stats/overview",
        headers={"Authorization": f"Bearer {token_user}"},
    )
    assert denied.status_code == 403

    # Tạo bài viết văn bản rồi báo cáo
    p_res = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_user}"},
        json={"post_type": "TEXT", "caption": "Nội dung thử nghiệm báo cáo #test"},
    )
    post_id = p_res.json()["data"]["id"]

    rep = await client.post(
        f"/api/v1/posts/{post_id}/report",
        headers={"Authorization": f"Bearer {token_admin}"},
        json={"reason_code": "SPAM", "description": "Spam test"},
    )
    assert rep.status_code == 201
    report_id = rep.json()["data"]["report_id"]

    # Admin xử lý gỡ bài -> ghi Audit Log
    resolved = await client.post(
        f"/api/v1/admin/reports/{report_id}/resolve",
        headers={"Authorization": f"Bearer {token_admin}"},
        json={"decision": "REMOVE_TARGET", "resolution_note": "Vi phạm spam"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["data"]["status"] == "RESOLVED_ACTIONED"

    # Bài viết đã bị gỡ không còn hiển thị
    gone = await client.get(f"/api/v1/posts/{post_id}")
    assert gone.status_code == 404

    logs = await client.get(
        "/api/v1/admin/audit-logs",
        headers={"Authorization": f"Bearer {token_admin}"},
    )
    assert logs.status_code == 200
    assert any(item["action"] == "REPORT_RESOLVE_REMOVE_TARGET" for item in logs.json()["data"])
