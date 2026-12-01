import asyncio
import io
import uuid
from pathlib import Path

import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared import redis_client
from core_shared.config import get_settings
from core_shared.email_sender import email_sender
from core_shared.rate_limit import rate_limiter
from modules.media_pipeline.processor import process_media_asset
from modules.users_auth.models import User


def _make_png(width: int = 24, height: int = 24) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(34, 211, 238)).save(buf, format="PNG")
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


async def _upload_ready_image(
    client: AsyncClient, db_session: AsyncSession, token: str, filename: str = "img.png"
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
    assert put.status_code == 200
    comp = await client.post(
        f"/api/v1/media/uploads/{media_id}/complete",
        headers={"Authorization": f"Bearer {token}"},
        json={"parts": [{"part_number": 1, "etag": put.json()["data"]["etag"]}]},
    )
    assert comp.status_code == 202
    await process_media_asset(db_session, media_id)
    return media_id


@pytest.mark.asyncio
async def test_post_crud_permissions_draft_and_mixed_media(
    client: AsyncClient,
    db_session: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path / "storage"))
    get_settings.cache_clear()

    try:
        tok_a, _ = await _register_verified(
            client, email="p5a@vyro.social", username="p5_author", display_name="Author A"
        )
        tok_b, _ = await _register_verified(
            client, email="p5b@vyro.social", username="p5_other", display_name="Other B"
        )

        # 3. Unauthenticated user cannot create post
        no_auth = await client.post(
            "/api/v1/posts", json={"post_type": "TEXT", "caption": "Unauthorized"}
        )
        assert no_auth.status_code == 401

        # 2. Empty text post rejected
        empty_text = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"post_type": "TEXT", "caption": "   "},
        )
        assert empty_text.status_code == 422

        # 1a. Draft post created and hidden from public feed/other user
        draft = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "post_type": "TEXT",
                "caption": "Draft #HiddenTag",
                "status": "DRAFT",
            },
        )
        assert draft.status_code == 201
        draft_id = draft.json()["data"]["id"]
        assert draft.json()["data"]["status"] == "DRAFT"

        other_draft = await client.get(
            f"/api/v1/posts/{draft_id}", headers={"Authorization": f"Bearer {tok_b}"}
        )
        assert other_draft.status_code == 404

        drafts_list = await client.get(
            "/api/v1/users/me/drafts", headers={"Authorization": f"Bearer {tok_a}"}
        )
        assert len(drafts_list.json()["data"]) == 1

        # 1b. Publish MIXED post with uploaded media
        img_id = await _upload_ready_image(client, db_session, tok_a)
        mixed = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "post_type": "MIXED",
                "caption": "Bài viết kết hợp #VyroMixed",
                "visibility": "PUBLIC",
                "media_items": [{"media_id": str(img_id), "sort_order": 0}],
            },
        )
        assert mixed.status_code == 201
        mixed_id = mixed.json()["data"]["id"]
        assert mixed.json()["data"]["post_type"] == "MIXED"
        assert len(mixed.json()["data"]["media"]) == 1

        # 4. Non-owner cannot edit post
        forb_edit = await client.patch(
            f"/api/v1/posts/{mixed_id}",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"caption": "Hacked"},
        )
        assert forb_edit.status_code == 403

        # Author can edit post & change visibility to PRIVATE
        ok_edit = await client.patch(
            f"/api/v1/posts/{mixed_id}",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"caption": "Đã chỉnh sửa #UpdatedTag", "visibility": "PRIVATE"},
        )
        assert ok_edit.status_code == 200
        assert ok_edit.json()["data"]["visibility"] == "PRIVATE"

        # 6 & 23. Private post cannot be viewed or shared by B
        priv_view = await client.get(
            f"/api/v1/posts/{mixed_id}", headers={"Authorization": f"Bearer {tok_b}"}
        )
        assert priv_view.status_code == 403
        priv_share = await client.post(
            f"/api/v1/posts/{mixed_id}/share", headers={"Authorization": f"Bearer {tok_b}"}
        )
        assert priv_share.status_code == 403

        # 5. Non-owner cannot delete post
        forb_del = await client.delete(
            f"/api/v1/posts/{mixed_id}", headers={"Authorization": f"Bearer {tok_b}"}
        )
        assert forb_del.status_code == 403
    finally:
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_follow_likes_comments_bookmarks_and_views(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    tok_a, id_a = await _register_verified(
        client, email="f1@vyro.social", username="fol_one", display_name="Follower One"
    )
    tok_b, id_b = await _register_verified(
        client, email="f2@vyro.social", username="fol_two", display_name="Follower Two"
    )

    # 8. Cannot follow self
    self_f = await client.post(
        f"/api/v1/users/{id_a}/follow", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert self_f.status_code == 422

    # 7 & 9. Follow + idempotent duplicate + lists + follow-status + suggestions
    sugg = await client.get(
        "/api/v1/users/suggestions", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert sugg.status_code == 200
    assert any(u["id"] == str(id_b) for u in sugg.json()["data"])

    f1 = await client.post(
        f"/api/v1/users/{id_b}/follow", headers={"Authorization": f"Bearer {tok_a}"}
    )
    f2 = await client.post(
        f"/api/v1/users/{id_b}/follow", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert f1.status_code == 200 and f2.status_code == 200
    assert f2.json()["data"]["followers_count"] == 1

    followers = await client.get(f"/api/v1/users/{id_b}/followers")
    assert len(followers.json()["data"]) == 1
    following = await client.get(f"/api/v1/users/{id_a}/following")
    assert len(following.json()["data"]) == 1
    fstat = await client.get(
        f"/api/v1/users/{id_b}/follow-status", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert fstat.json()["data"]["following_status"] == "ACCEPTED"

    # B creates post
    p_res = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"post_type": "TEXT", "caption": "Xin chào #VyroFeed #Tech"},
    )
    post_id = p_res.json()["data"]["id"]

    # 10, 11, 12. Like, duplicate like, likes list, unlike, safe count >= 0
    await client.post(f"/api/v1/posts/{post_id}/like", headers={"Authorization": f"Bearer {tok_a}"})
    dup_like = await client.post(
        f"/api/v1/posts/{post_id}/like", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert dup_like.json()["data"]["count"] == 1

    likes_users = await client.get(
        f"/api/v1/posts/{post_id}/likes", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert len(likes_users.json()["data"]) == 1

    unlike1 = await client.delete(
        f"/api/v1/posts/{post_id}/like", headers={"Authorization": f"Bearer {tok_a}"}
    )
    unlike2 = await client.delete(
        f"/api/v1/posts/{post_id}/like", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert unlike1.json()["data"]["count"] == 0
    assert unlike2.json()["data"]["count"] == 0

    # 13, 14, 15. Comment, reply, edit comment, forbid non-owner edit, replies endpoint
    c_res = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"content": "Bình luận gốc"},
    )
    c_id = c_res.json()["data"]["id"]

    bad_c_edit = await client.patch(
        f"/api/v1/comments/{c_id}",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"content": "Sửa lén"},
    )
    assert bad_c_edit.status_code == 403

    ok_c_edit = await client.patch(
        f"/api/v1/comments/{c_id}",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"content": "Bình luận đã chỉnh sửa"},
    )
    assert ok_c_edit.status_code == 200
    assert ok_c_edit.json()["data"]["content"] == "Bình luận đã chỉnh sửa"

    rep_res = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"content": "Phản hồi của tác giả", "parent_comment_id": c_id},
    )
    assert rep_res.status_code == 201
    replies_list = await client.get(f"/api/v1/comments/{c_id}/replies")
    assert len(replies_list.json()["data"]) == 1

    # 16 & 17. Bookmark & private bookmark isolation
    bm = await client.post(
        f"/api/v1/posts/{post_id}/bookmark", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert bm.json()["data"]["active"] is True
    bm_a = await client.get(
        "/api/v1/users/me/bookmarks", headers={"Authorization": f"Bearer {tok_a}"}
    )
    bm_b = await client.get(
        "/api/v1/users/me/bookmarks", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert len(bm_a.json()["data"]) == 1
    assert len(bm_b.json()["data"]) == 0

    # 22. View tracking deduplicates repeat requests
    v1 = await client.post(
        f"/api/v1/posts/{post_id}/view",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"watch_duration_ms": 3000},
    )
    v2 = await client.post(
        f"/api/v1/posts/{post_id}/view",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"watch_duration_ms": 3000},
    )
    assert v1.json()["data"]["counted"] is True
    assert v1.json()["data"]["views_count"] == 1
    assert v2.json()["data"]["counted"] is False
    assert v2.json()["data"]["views_count"] == 1

    # 23. Share dedupe & share-link
    s1 = await client.post(
        f"/api/v1/posts/{post_id}/share",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"share_type": "LINK"},
    )
    s2 = await client.post(
        f"/api/v1/posts/{post_id}/share",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"share_type": "LINK"},
    )
    assert s1.json()["data"]["count"] == 1
    assert s2.json()["data"]["count"] == 1
    slink = await client.get(f"/api/v1/posts/{post_id}/share-link")
    assert slink.status_code == 200
    assert post_id in slink.json()["data"]["share_url"]

    # Unused variable check & DB verify
    row = (await db_session.execute(select(User).where(User.id == id_a))).scalar_one()
    assert row.username == "fol_one"


@pytest.mark.asyncio
async def test_feeds_cursor_pagination_hashtags_and_rate_limit(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    rate_limiter._local_buckets.clear()
    tok_a, _ = await _register_verified(
        client, email="feed1@vyro.social", username="feed_one", display_name="Feed One"
    )
    tok_b, id_b = await _register_verified(
        client, email="feed2@vyro.social", username="feed_two", display_name="Feed Two"
    )

    await client.post(f"/api/v1/users/{id_b}/follow", headers={"Authorization": f"Bearer {tok_a}"})

    # B creates 3 public posts + 1 deleted post
    created_ids: list[str] = []
    for idx in range(3):
        res = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"post_type": "TEXT", "caption": f"Post #{idx} #CursorTag"},
        )
        assert res.status_code == 201
        created_ids.append(res.json()["data"]["id"])
        await asyncio.sleep(0.01)

    del_post = await client.post(
        "/api/v1/posts",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"post_type": "TEXT", "caption": "Deleted post #CursorTag"},
    )
    del_id = del_post.json()["data"]["id"]
    await client.delete(f"/api/v1/posts/{del_id}", headers={"Authorization": f"Bearer {tok_b}"})

    # 18. Hashtag case-insensitive search + posts filter
    ht_search = await client.get("/api/v1/hashtags/search?q=cursortag")
    assert ht_search.status_code == 200
    assert ht_search.json()["data"][0]["posts_count"] == 3

    ht_posts = await client.get("/api/v1/hashtags/CURSORTAG/posts?sort=recent")
    assert len(ht_posts.json()["data"]) == 3

    # 19 & 20 & 21. Following + For You + Cursor Pagination (no duplicates, no deleted)
    p1 = await client.get(
        "/api/v1/feed/following?limit=2", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert p1.status_code == 200
    assert len(p1.json()["data"]) == 2
    assert p1.json()["meta"]["has_more"] is True
    cursor = p1.json()["meta"]["next_cursor"]

    p2 = await client.get(
        f"/api/v1/feed/following?limit=2&cursor={cursor}",
        headers={"Authorization": f"Bearer {tok_a}"},
    )
    assert len(p2.json()["data"]) == 1
    ids_p1 = {x["id"] for x in p1.json()["data"]}
    ids_p2 = {x["id"] for x in p2.json()["data"]}
    assert ids_p1.isdisjoint(ids_p2)
    assert del_id not in (ids_p1 | ids_p2)

    fy = await client.get(
        "/api/v1/feed/for-you?limit=10", headers={"Authorization": f"Bearer {tok_a}"}
    )
    assert fy.status_code == 200
    fy_ids = {x["id"] for x in fy.json()["data"]}
    assert del_id not in fy_ids
    assert set(created_ids).issubset(fy_ids)
    assert fy.json()["meta"]["has_more"] is False

    # 24. Rate limit on create post (limit=30 / 60s -> force local bucket over limit)
    for i in range(28):
        res_ok = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"post_type": "TEXT", "caption": f"RL check {i}"},
        )
        if res_ok.status_code == 429:
            break
    # Verify at most 35 posts total triggers 429 cleanly
    hit_429 = False
    for i in range(10):
        r_rl = await client.post(
            "/api/v1/posts",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"post_type": "TEXT", "caption": f"RL trigger {i}"},
        )
        if r_rl.status_code == 429:
            hit_429 = True
            assert r_rl.json()["error"]["code"] == "RATE_LIMITED"
            break
    assert hit_429 is True
