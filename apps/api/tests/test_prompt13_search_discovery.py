import io
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared import redis_client
from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.email_sender import email_sender
from core_shared.rate_limit import rate_limiter
from modules.discovery_search.cache import search_cache
from modules.media_pipeline.processor import process_media_asset
from modules.social_feed.models import Post
from modules.trust_safety.models import SpamEvent
from modules.users_auth.models import User, UserProfile


def _make_png(width: int = 24, height: int = 24) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(99, 102, 241)).save(buf, format="PNG")
    return buf.getvalue()


async def _register_verified(
    client: AsyncClient, *, email: str, username: str, display_name: str
) -> tuple[str, uuid.UUID]:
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
    return str(v.json()["data"]["access_token"]), uid


async def _upload_ready_video(
    client: AsyncClient, db_session: AsyncSession, token: str, filename: str = "clip.mp4"
) -> uuid.UUID:
    # Tạo MP4 hợp lệ tối thiểu theo magic bytes ftyp để test pipeline tìm kiếm video
    raw = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom" + b"\x00" * 64
    init = await client.post(
        "/api/v1/media/uploads/init",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "media_kind": "VIDEO",
            "filename": filename,
            "declared_mime": "video/mp4",
            "size_bytes": len(raw),
        },
    )
    assert init.status_code == 201, init.text
    media_id = uuid.UUID(init.json()["data"]["media_id"])
    put = await client.put(
        f"/api/v1/media/uploads/{media_id}/chunks/1",
        headers={"Authorization": f"Bearer {token}"},
        content=raw,
    )
    assert put.status_code == 200, put.text
    comp = await client.post(
        f"/api/v1/media/uploads/{media_id}/complete",
        headers={"Authorization": f"Bearer {token}"},
        json={"parts": [{"part_number": 1, "etag": put.json()["data"]["etag"]}]},
    )
    assert comp.status_code == 202, comp.text
    from modules.media_pipeline.models import MediaAsset

    asset = await db_session.get(MediaAsset, media_id)
    assert asset is not None
    asset.status = "READY"
    asset.scan_status = "CLEAN"
    asset.public_url = f"/media/processed/{media_id}/clip.mp4"
    asset.mp4_fallback_url = f"/media/processed/{media_id}/clip.mp4"
    asset.thumbnail_url = f"/media/processed/{media_id}/thumb.jpg"
    await db_session.commit()
    return media_id


async def _upload_ready_image(
    client: AsyncClient, db_session: AsyncSession, token: str, filename: str = "photo.png"
) -> uuid.UUID:
    raw = _make_png()
    init = await client.post(
        "/api/v1/media/uploads/init",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "media_kind": "IMAGE",
            "filename": filename,
            "declared_mime": "image/png",
            "size_bytes": len(raw),
        },
    )
    assert init.status_code == 201, init.text
    media_id = uuid.UUID(init.json()["data"]["media_id"])
    put = await client.put(
        f"/api/v1/media/uploads/{media_id}/chunks/1",
        headers={"Authorization": f"Bearer {token}"},
        content=raw,
    )
    assert put.status_code == 200, put.text
    comp = await client.post(
        f"/api/v1/media/uploads/{media_id}/complete",
        headers={"Authorization": f"Bearer {token}"},
        json={"parts": [{"part_number": 1, "etag": put.json()["data"]["etag"]}]},
    )
    assert comp.status_code == 202, comp.text
    await process_media_asset(db_session, media_id)
    return media_id


@pytest.mark.asyncio
async def test_search_users_vietnamese_diacritics_ranking_and_filters(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    rate_limiter._local_buckets.clear()
    search_cache._mem.clear()

    token_ai, uid_ai = await _register_verified(
        client, email="minhai@vyro.vn", username="minh_ai", display_name="Minh Trí tuệ nhân tạo"
    )
    _, uid_vlog = await _register_verified(
        client, email="minhvlog@vyro.vn", username="minh_vlog", display_name="Minh Đời Sống"
    )
    token_priv, uid_priv = await _register_verified(
        client, email="secret@vyro.vn", username="secret_ai", display_name="Tài khoản Bí mật"
    )

    # Cập nhật creator_category, bio, is_verified & private toggle
    await client.patch(
        "/api/v1/users/me/profile",
        headers={"Authorization": f"Bearer {token_ai}"},
        json={
            "bio": "Chuyên gia Công nghệ AI tại Việt Nam",
            "creator_category": "AI",
        },
    )
    await client.patch(
        "/api/v1/users/me/privacy",
        headers={"Authorization": f"Bearer {token_priv}"},
        json={"is_private_account": True},
    )
    await client.patch(
        "/api/v1/users/me/profile",
        headers={"Authorization": f"Bearer {token_priv}"},
        json={"bio": "Tiểu sử bí mật riêng tư", "creator_category": "Private"},
    )

    p_ai = (
        await db_session.execute(select(UserProfile).where(UserProfile.user_id == uid_ai))
    ).scalar_one()
    p_ai.is_verified = True
    p_ai.followers_count = 1500
    await db_session.commit()

    # 1. Tìm tiếng Việt KHÔNG DẤU ("cong nghe ai") -> khớp bio "Công nghệ AI" có dấu
    r_vn = await client.get("/api/v1/search", params={"q": "cong nghe ai", "type": "users"})
    assert r_vn.status_code == 200, r_vn.text
    users_vn = r_vn.json()["data"]["users"]
    assert any(u["username"] == "minh_ai" for u in users_vn)

    # 2. Exact username ranking ("minh_ai") > partial ("minh_vlog")
    r_exact = await client.get("/api/v1/search/users", params={"q": "minh_ai"})
    assert r_exact.status_code == 200
    assert r_exact.json()["data"][0]["username"] == "minh_ai"

    # 3. Verified & category filters
    r_filt = await client.get(
        "/api/v1/search",
        params={"q": "minh", "type": "users", "verified_only": "true", "category": "AI"},
    )
    assert r_filt.status_code == 200
    assert [u["username"] for u in r_filt.json()["data"]["users"]] == ["minh_ai"]

    # 4. Private account bio & followers_count are redacted + not searchable by private bio
    r_priv = await client.get("/api/v1/search/users", params={"q": "secret_ai"})
    assert r_priv.status_code == 200
    priv_item = next(u for u in r_priv.json()["data"] if u["id"] == str(uid_priv))
    assert priv_item["bio"] == ""
    assert priv_item["followers_count"] == 0

    r_priv_bio = await client.get("/api/v1/search/users", params={"q": "rieng tu"})
    assert r_priv_bio.status_code == 200
    assert all(u["id"] != str(uid_priv) for u in r_priv_bio.json()["data"])
    assert uid_vlog != uid_ai


@pytest.mark.asyncio
async def test_search_posts_videos_comments_hashtags_and_sorting(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()
    rate_limiter._local_buckets.clear()
    search_cache._mem.clear()

    token_c, _ = await _register_verified(
        client, email="creator13@vyro.vn", username="creator13", display_name="Creator Công Nghệ"
    )
    vid_id = await _upload_ready_video(client, db_session, token_c, "ai_demo.mp4")
    img_id = await _upload_ready_image(client, db_session, token_c, "setup.png")

    p_vid = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_c}"},
        json={
            "post_type": "VIDEO",
            "caption": "Video hướng dẫn Công nghệ AI siêu mượt #CongNgheAI #VyroCreator",
            "visibility": "PUBLIC",
            "media_items": [{"media_id": str(vid_id), "sort_order": 0}],
        },
    )
    assert p_vid.status_code == 201, p_vid.text
    vid_post_id = uuid.UUID(p_vid.json()["data"]["id"])

    p_img = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_c}"},
        json={
            "post_type": "IMAGE",
            "caption": "Ảnh bàn làm việc Công nghệ AI tối giản #CongNgheAI",
            "visibility": "PUBLIC",
            "media_items": [{"media_id": str(img_id), "sort_order": 0}],
        },
    )
    assert p_img.status_code == 201
    img_post_id = uuid.UUID(p_img.json()["data"]["id"])

    # Đặt views & likes khác nhau để kiểm tra sort=viewed & sort=liked
    v_row = await db_session.get(Post, vid_post_id)
    i_row = await db_session.get(Post, img_post_id)
    assert v_row is not None and i_row is not None
    v_row.views_count = 500
    v_row.likes_count = 10
    i_row.views_count = 20
    i_row.likes_count = 95
    await db_session.commit()

    # Comment chứa từ khóa tiếng Việt
    cmt = await client.post(
        f"/api/v1/posts/{vid_post_id}/comments",
        headers={"Authorization": f"Bearer {token_c}"},
        json={"content": "Kinh nghiệm dựng video AI cực nhanh trên VYRO"},
    )
    assert cmt.status_code == 201

    # Tìm global không dấu
    r_all = await client.get("/api/v1/search", params={"q": "cong nghe ai", "type": "all"})
    assert r_all.status_code == 200
    data = r_all.json()["data"]
    assert any(v["id"] == str(vid_post_id) for v in data["videos"])
    assert any(im["id"] == str(img_post_id) for im in data["images"])
    assert any(h["tag"] == "congngheai" for h in data["hashtags"])

    # Tìm bình luận không dấu
    r_cmt = await client.get("/api/v1/search/comments", params={"q": "dung video ai"})
    assert r_cmt.status_code == 200
    assert len(r_cmt.json()["data"]) >= 1

    # Sắp xếp viewed vs liked
    r_viewed = await client.get(
        "/api/v1/search/posts", params={"q": "cong nghe ai", "sort": "viewed"}
    )
    assert r_viewed.json()["data"][0]["id"] == str(vid_post_id)

    r_liked = await client.get(
        "/api/v1/search/posts", params={"q": "cong nghe ai", "sort": "liked"}
    )
    assert r_liked.json()["data"][0]["id"] == str(img_post_id)

    # Cursor pagination limit=1
    page1 = await client.get("/api/v1/search/posts", params={"q": "cong nghe ai", "limit": 1})
    assert page1.status_code == 200
    assert len(page1.json()["data"]) == 1
    assert page1.json()["meta"]["has_more"] is True
    cur = page1.json()["meta"]["next_cursor"]
    page2 = await client.get(
        "/api/v1/search/posts", params={"q": "cong nghe ai", "limit": 1, "cursor": cur}
    )
    assert len(page2.json()["data"]) == 1
    assert page2.json()["data"][0]["id"] != page1.json()["data"][0]["id"]


@pytest.mark.asyncio
async def test_search_block_mute_moderation_and_history_privacy(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    rate_limiter._local_buckets.clear()
    search_cache._mem.clear()

    token_a, _ = await _register_verified(
        client, email="viewer_a@vyro.vn", username="viewer_a", display_name="Viewer A"
    )
    token_b, uid_b = await _register_verified(
        client, email="blocked_b@vyro.vn", username="blocked_b", display_name="Blocked B"
    )
    token_c, uid_c = await _register_verified(
        client, email="muted_c@vyro.vn", username="muted_c", display_name="Muted C"
    )

    pb = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_b}"},
        json={"post_type": "TEXT", "caption": "Từ khóa chung antoan từ B", "visibility": "PUBLIC"},
    )
    pc = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_c}"},
        json={"post_type": "TEXT", "caption": "Từ khóa chung antoan từ C", "visibility": "PUBLIC"},
    )
    p_priv = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_c}"},
        json={"post_type": "TEXT", "caption": "Bài viết riêng tư antoan", "visibility": "PRIVATE"},
    )
    p_rej = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_c}"},
        json={"post_type": "TEXT", "caption": "Bài viết bị ẩn antoan", "visibility": "PUBLIC"},
    )
    rej_row = await db_session.get(Post, uuid.UUID(p_rej.json()["data"]["id"]))
    assert rej_row is not None
    rej_row.moderation_status = "REJECTED"
    await db_session.commit()

    # User A block B và mute C
    await client.post(
        f"/api/v1/users/{uid_b}/block", headers={"Authorization": f"Bearer {token_a}"}
    )
    await client.post(
        f"/api/v1/users/{uid_c}/mute",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"mute_posts": True, "mute_comments": True},
    )

    # Search dưới quyền User A
    r = await client.get(
        "/api/v1/search",
        headers={"Authorization": f"Bearer {token_a}"},
        params={"q": "antoan", "type": "all"},
    )
    assert r.status_code == 200
    body = r.json()["data"]
    post_ids = {p["id"] for p in body["posts"]}
    assert pb.json()["data"]["id"] not in post_ids
    assert pc.json()["data"]["id"] not in post_ids
    assert p_priv.json()["data"]["id"] not in post_ids
    assert p_rej.json()["data"]["id"] not in post_ids

    # Autocomplete của A không gợi ý user B đã block
    sug = await client.get(
        "/api/v1/search/suggestions",
        headers={"Authorization": f"Bearer {token_a}"},
        params={"q": "blocked_b"},
    )
    assert all(u["id"] != str(uid_b) for u in sug.json()["data"]["users"])

    # Lịch sử riêng tư: B tìm từ khóa nhạy cảm, A không bao giờ thấy ở history hay autocomplete
    await client.get(
        "/api/v1/search",
        headers={"Authorization": f"Bearer {token_b}"},
        params={"q": "bimatriengtu"},
    )
    hist_a = await client.get(
        "/api/v1/users/me/search-history",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert hist_a.status_code == 200
    a_queries = [h["query_text"] for h in hist_a.json()["data"]]
    assert "antoan" in a_queries
    assert "bimatriengtu" not in a_queries

    sug_a = await client.get(
        "/api/v1/search/suggestions",
        headers={"Authorization": f"Bearer {token_a}"},
        params={"q": "bi"},
    )
    assert "bimatriengtu" not in sug_a.json()["data"]["recent_history"]

    # Xóa từng mục & xóa toàn bộ lịch sử
    hid = hist_a.json()["data"][0]["id"]
    del_one = await client.delete(
        f"/api/v1/users/me/search-history/{hid}",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert del_one.status_code == 200
    clear_all = await client.delete(
        "/api/v1/users/me/search-history",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert clear_all.status_code == 200
    hist_after = await client.get(
        "/api/v1/users/me/search-history",
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert hist_after.json()["data"] == []


@pytest.mark.asyncio
async def test_hashtag_trending_antispam_recs_and_admin_analytics(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    rate_limiter._local_buckets.clear()
    search_cache._mem.clear()

    token_u, uid_u = await _register_verified(
        client, email="good_creator@vyro.vn", username="good_creator", display_name="Good Creator"
    )
    token_spam, uid_spam = await _register_verified(
        client, email="spam_bot@vyro.vn", username="spam_bot", display_name="Spam Bot"
    )

    # Khi dữ liệu ít (< 3 bài) -> Trending phải trung thực has_sufficient_data=False
    await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_u}"},
        json={"post_type": "TEXT", "caption": "Bài đầu tiên #TechVN #AI", "visibility": "PUBLIC"},
    )
    tr_low = await client.get("/api/v1/explore/trending", params={"window": "24h"})
    assert tr_low.status_code == 200
    assert tr_low.json()["data"]["has_sufficient_data"] is False

    # Đăng thêm bài để đủ >= 3 bài và kiểm tra anti-spam weighting
    p2 = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_u}"},
        json={"post_type": "TEXT", "caption": "Bài chất lượng cao #TechVN", "visibility": "PUBLIC"},
    )
    p2_id = uuid.UUID(p2.json()["data"]["id"])
    p2_row = await db_session.get(Post, p2_id)
    assert p2_row is not None
    p2_row.likes_count = 30
    p2_row.views_count = 300

    p_sp = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {token_spam}"},
        json={"post_type": "TEXT", "caption": "Mua ngay spam link #TechVN", "visibility": "PUBLIC"},
    )
    p_sp_id = uuid.UUID(p_sp.json()["data"]["id"])
    p_sp_row = await db_session.get(Post, p_sp_id)
    assert p_sp_row is not None
    p_sp_row.likes_count = 35
    p_sp_row.views_count = 310
    db_session.add(
        SpamEvent(
            id=generate_uuid7(),
            user_id=uid_spam,
            event_type="POST_BURST",
            severity="HIGH",
            risk_score=0.95,
            action_taken="RATE_LIMITED",
            signals_json={"reason": "burst"},
            created_at=datetime.now(UTC) - timedelta(minutes=10),
        )
    )
    await db_session.commit()
    search_cache._mem.clear()

    tr_full = await client.get("/api/v1/explore/trending", params={"window": "24h"})
    assert tr_full.status_code == 200
    assert tr_full.json()["data"]["has_sufficient_data"] is True
    # Bài viết sạch của good_creator xếp trên bài của spam_bot dù tương tác thô ngang nhau
    ordered_ids = [item["id"] for item in tr_full.json()["data"]["posts"]]
    assert ordered_ids.index(str(p2_id)) < ordered_ids.index(str(p_sp_id))

    # Hashtag detail + follow + related
    tag_detail = await client.get("/api/v1/hashtags/techvn")
    assert tag_detail.status_code == 200
    assert any(h["tag"] == "ai" for h in tag_detail.json()["data"]["related_hashtags"])

    f_tag = await client.post(
        "/api/v1/hashtags/techvn/follow",
        headers={"Authorization": f"Bearer {token_u}"},
    )
    assert f_tag.json()["data"]["following"] is True
    my_tags = await client.get(
        "/api/v1/users/me/followed-hashtags",
        headers={"Authorization": f"Bearer {token_u}"},
    )
    assert any(t["tag"] == "techvn" for t in my_tags.json()["data"])

    # Recommendation feedback (NOT_INTERESTED) ẩn bài đó khỏi /explore/recommended
    fb = await client.post(
        f"/api/v1/recommendations/{p_sp_id}/feedback",
        headers={"Authorization": f"Bearer {token_u}"},
        json={"feedback_type": "NOT_INTERESTED"},
    )
    assert fb.status_code == 200
    recs = await client.get(
        "/api/v1/explore/recommended",
        headers={"Authorization": f"Bearer {token_u}"},
    )
    assert str(p_sp_id) not in [x["id"] for x in recs.json()["data"]]

    # User interests CRUD & reset
    patch_int = await client.patch(
        "/api/v1/users/me/interests",
        headers={"Authorization": f"Bearer {token_u}"},
        json={"preferred_topics": ["AI", "Camera"]},
    )
    assert patch_int.json()["data"]["preferred_topics"] == ["ai", "camera"]
    reset_int = await client.patch(
        "/api/v1/users/me/interests",
        headers={"Authorization": f"Bearer {token_u}"},
        json={"reset": True},
    )
    assert reset_int.json()["data"]["preferred_topics"] == []
    assert reset_int.json()["data"]["hidden_post_ids"] == []

    # Cache invalidation khi xóa bài viết
    await client.get("/api/v1/search/posts", params={"q": "chất lượng cao"})
    del_p2 = await client.delete(
        f"/api/v1/posts/{p2_id}",
        headers={"Authorization": f"Bearer {token_u}"},
    )
    assert del_p2.status_code == 200
    after_del = await client.get("/api/v1/search/posts", params={"q": "chất lượng cao"})
    assert str(p2_id) not in [x["id"] for x in after_del.json()["data"]]

    # Admin analytics RBAC & privacy
    non_admin = await client.get(
        "/api/v1/admin/search/analytics",
        headers={"Authorization": f"Bearer {token_u}"},
    )
    assert non_admin.status_code == 403

    u_row = await db_session.get(User, uid_u)
    assert u_row is not None
    u_row.role = "ADMIN"
    await db_session.commit()

    admin_ok = await client.get(
        "/api/v1/admin/search/analytics",
        headers={"Authorization": f"Bearer {token_u}"},
    )
    assert admin_ok.status_code == 200
    analytics = admin_ok.json()["data"]
    assert "total_searches" in analytics
    assert "popular_queries" in analytics
    assert "user_id" not in analytics
