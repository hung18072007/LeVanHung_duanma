import asyncio
import tempfile
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared import redis_client
from core_shared.database import (
    Base,
    create_engine_and_sessionmaker,
    get_db_session,
    set_session_factory_override,
)
from core_shared.email_sender import email_sender
from core_shared.storage import StorageAdapter
from main import create_app
from modules.media_pipeline.models import MediaAsset
from modules.social_feed.models import WatchEvent
from modules.users_auth.models import User


async def _create_user(client: AsyncClient, prefix: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    username = f"{prefix}_{suffix}"
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": f"User {prefix}",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201, reg.text
    uid = str(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200, ver.text
    return {"user_id": uid, "token": str(ver.json()["data"]["access_token"]), "username": username}


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_creator_analytics_rollup_filters_buff_views_and_sponsored_posts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator = await _create_user(client, "creator_an")
    viewer_1 = await _create_user(client, "viewer1")
    viewer_2 = await _create_user(client, "viewer2")

    post_res = await client.post(
        "/api/v1/posts",
        headers=_auth(creator["token"]),
        json={
            "post_type": "TEXT",
            "caption": "Video review tài trợ #sponsor",
            "visibility": "PUBLIC",
            "is_sponsored": True,
        },
    )
    assert post_res.status_code == 201
    post_data = post_res.json()["data"]
    assert post_data["is_sponsored"] is True
    post_id = uuid.UUID(post_data["id"])

    now = datetime.now(UTC)
    db_session.add_all(
        [
            # Lượt xem < 3000ms -> phải bị lọc bỏ (chống buff view)
            WatchEvent(
                user_id=uuid.UUID(viewer_1["user_id"]),
                post_id=post_id,
                watch_duration_ms=1200,
                watched_at=now,
            ),
            # 2 lượt xem hợp lệ của cùng viewer_1 trong ngày -> chỉ tính 1 unique view
            WatchEvent(
                user_id=uuid.UUID(viewer_1["user_id"]),
                post_id=post_id,
                watch_duration_ms=5000,
                watched_at=now,
            ),
            WatchEvent(
                user_id=uuid.UUID(viewer_1["user_id"]),
                post_id=post_id,
                watch_duration_ms=5000,
                watched_at=now,
            ),
            # 1 lượt xem hợp lệ của viewer_2
            WatchEvent(
                user_id=uuid.UUID(viewer_2["user_id"]),
                post_id=post_id,
                watch_duration_ms=8000,
                watched_at=now,
            ),
        ]
    )
    await db_session.commit()

    ov_res = await client.get(
        "/api/v1/creator/analytics/overview?range=7d", headers=_auth(creator["token"])
    )
    assert ov_res.status_code == 200
    ov = ov_res.json()["data"]
    assert ov["summary"]["views"] == 2
    assert len(ov["top_posts"]) == 1
    assert ov["top_posts"][0]["is_sponsored"] is True


@pytest.mark.asyncio
async def test_wallet_idempotency_subscription_commerce_and_admin_ops(
    client: AsyncClient, db_session: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCAL_STORAGE_DIR", str(tmp_path))
    from core_shared.config import get_settings

    get_settings.cache_clear()

    creator = await _create_user(client, "creator_w")
    fan = await _create_user(client, "fan_w")
    admin = await _create_user(client, "admin_w")
    admin_row = (
        await db_session.execute(select(User).where(User.id == uuid.UUID(admin["user_id"])))
    ).scalar_one()
    admin_row.role = "ADMIN"
    await db_session.commit()

    # Bật kiếm tiền cho creator
    mon_res = await client.patch(
        "/api/v1/creator/wallet/monetization",
        headers=_auth(creator["token"]),
        json={"monetization_enabled": True},
    )
    assert mon_res.status_code == 200
    assert mon_res.json()["data"]["monetization_enabled"] is True

    # Fan nạp 100.000 VND với Idempotency-Key (gửi lặp 2 lần không cộng đúp)
    topup_key = f"topup-{uuid.uuid4()}"
    for _ in range(2):
        t_res = await client.post(
            "/api/v1/creator/wallet/topup",
            headers={**_auth(fan["token"]), "Idempotency-Key": topup_key},
            json={"amount": 100_000, "provider": "VNPAY_SANDBOX"},
        )
        assert t_res.status_code == 200

    fan_wallet_1 = (await client.get("/api/v1/creator/wallet", headers=_auth(fan["token"]))).json()[
        "data"
    ]
    assert fan_wallet_1["available_balance"] == 100_000

    # Fan tặng quà 25.000 VND (lặp key không trừ đúp)
    gift_key = f"gift-{uuid.uuid4()}"
    for _ in range(2):
        g_res = await client.post(
            "/api/v1/creator/gifts/send",
            headers={**_auth(fan["token"]), "Idempotency-Key": gift_key},
            json={"creator_id": creator["user_id"], "amount": 25_000, "gift_name": "Tên lửa"},
        )
        assert g_res.status_code == 200

    # Vượt số dư bị chặn 422
    over_res = await client.post(
        "/api/v1/creator/gifts/send",
        headers={**_auth(fan["token"]), "Idempotency-Key": f"over-{uuid.uuid4()}"},
        json={"creator_id": creator["user_id"], "amount": 200_000},
    )
    assert over_res.status_code == 422

    # Fan đăng ký hội viên 30.000 VND
    sub_res = await client.post(
        "/api/v1/creator/subscriptions",
        headers={**_auth(fan["token"]), "Idempotency-Key": f"sub-{uuid.uuid4()}"},
        json={"creator_id": creator["user_id"], "tier_name": "VIP", "price_amount": 30_000},
    )
    assert sub_res.status_code == 200
    assert sub_res.json()["data"]["status"] == "ACTIVE"

    creator_wallet = (
        await client.get("/api/v1/creator/wallet", headers=_auth(creator["token"]))
    ).json()["data"]
    assert creator_wallet["available_balance"] == 55_000

    # Creator tạo 2 yêu cầu rút tiền 15.000 VND -> Admin duyệt 1 và từ chối (hoàn tiền) 1
    p1 = (
        await client.post(
            "/api/v1/creator/payouts",
            headers={**_auth(creator["token"]), "Idempotency-Key": f"p1-{uuid.uuid4()}"},
            json={"amount": 15_000, "destination_info": "VCB 123456789"},
        )
    ).json()["data"]
    p2 = (
        await client.post(
            "/api/v1/creator/payouts",
            headers={**_auth(creator["token"]), "Idempotency-Key": f"p2-{uuid.uuid4()}"},
            json={"amount": 15_000, "destination_info": "MOMO 0900000000"},
        )
    ).json()["data"]

    res_approve = await client.post(
        f"/api/v1/admin/payouts/{p1['id']}/resolve",
        headers=_auth(admin["token"]),
        json={"decision": "APPROVE", "review_note": "Đã chuyển khoản thành công"},
    )
    assert res_approve.status_code == 200
    assert res_approve.json()["data"]["status"] == "APPROVED"

    res_reject = await client.post(
        f"/api/v1/admin/payouts/{p2['id']}/resolve",
        headers=_auth(admin["token"]),
        json={"decision": "REJECT", "review_note": "Sai thông tin tài khoản"},
    )
    assert res_reject.status_code == 200
    assert res_reject.json()["data"]["status"] == "REJECTED"

    creator_wallet_after = (
        await client.get("/api/v1/creator/wallet", headers=_auth(creator["token"]))
    ).json()["data"]
    assert creator_wallet_after["available_balance"] == 40_000
    assert creator_wallet_after["pending_balance"] == 0

    # Commerce product + tag lên bài đăng
    post_res = await client.post(
        "/api/v1/posts",
        headers=_auth(creator["token"]),
        json={"post_type": "TEXT", "caption": "Review tai nghe mới", "visibility": "PUBLIC"},
    )
    post_id = post_res.json()["data"]["id"]
    prod = (
        await client.post(
            "/api/v1/commerce/products",
            headers=_auth(creator["token"]),
            json={
                "title": "Tai nghe Studio Pro",
                "price_amount": 499_000,
                "external_or_shop_url": "https://shop.vyro.local/tai-nghe",
            },
        )
    ).json()["data"]
    tag_res = await client.post(
        f"/api/v1/posts/{post_id}/product-tags",
        headers=_auth(creator["token"]),
        json={"product_id": prod["id"], "pos_x": 0.4, "pos_y": 0.6},
    )
    assert tag_res.status_code == 200
    assert tag_res.json()["data"]["product_title"] == "Tai nghe Studio Pro"

    # Admin Storage Summary & Cleanup
    storage = StorageAdapter()
    storage.write_local_bytes(storage.quarantine_bucket, "orphan/bad.mp4", b"orphan")
    db_session.add(
        MediaAsset(
            id=uuid.uuid4(),
            owner_id=uuid.UUID(creator["user_id"]),
            media_kind="VIDEO",
            status="INITIATED",
            original_filename="bad.mp4",
            declared_mime="video/mp4",
            size_bytes=6,
            quarantine_key="orphan/bad.mp4",
            expires_at=datetime.now(UTC) - timedelta(hours=30),
        )
    )
    await db_session.commit()

    sum_res = await client.get("/api/v1/admin/storage/summary", headers=_auth(admin["token"]))
    assert sum_res.status_code == 200
    assert sum_res.json()["data"]["stale_orphan_count"] >= 1

    clean_res = await client.post(
        "/api/v1/admin/storage/cleanup",
        headers=_auth(admin["token"]),
        json={"include_failed": True, "reason": "Dọn file bỏ dở quá 24h"},
    )
    assert clean_res.status_code == 200
    assert clean_res.json()["data"]["cleaned_count"] >= 1


@pytest.mark.asyncio
async def test_concurrent_gifts_zero_balance_drift(monkeypatch: pytest.MonkeyPatch) -> None:
    """Kiểm thử đồng thời 40 giao dịch tặng quà cùng lúc không âm số dư và không lệch 1 VND."""
    monkeypatch.setenv("APP_ENV", "test")
    from core_shared.config import get_settings

    get_settings.cache_clear()

    fake_pipe = MagicMock()
    fake_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    fake_redis = AsyncMock()
    fake_redis.ping = AsyncMock(return_value=True)
    fake_redis.pipeline = MagicMock(return_value=fake_pipe)
    monkeypatch.setattr(redis_client, "_redis_pool", fake_redis)

    with tempfile.TemporaryDirectory() as tmpdir:
        db_file = Path(tmpdir) / "concurrent_wallet.db"
        engine, session_factory = create_engine_and_sessionmaker(
            f"sqlite+aiosqlite:///{db_file.as_posix()}?timeout=30"
        )

        @event.listens_for(engine.sync_engine, "connect")
        def _set_sqlite_pragma(dbapi_conn: object, _: object) -> None:
            cursor = dbapi_conn.cursor()  # type: ignore[attr-defined]
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA busy_timeout=30000")
            cursor.close()

        set_session_factory_override(session_factory)
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

        app = create_app()

        async def per_request_db() -> AsyncGenerator[AsyncSession, None]:
            async with session_factory() as session:
                yield session

        app.dependency_overrides[get_db_session] = per_request_db
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as c_client:
            fan = await _create_user(c_client, "conc_fan")
            creator = await _create_user(c_client, "conc_cr")

            topup = await c_client.post(
                "/api/v1/creator/wallet/topup",
                headers={**_auth(fan["token"]), "Idempotency-Key": f"init-{uuid.uuid4()}"},
                json={"amount": 50_000, "provider": "VNPAY_SANDBOX"},
            )
            assert topup.status_code == 200

            async def send_one(idx: int) -> int:
                r = await c_client.post(
                    "/api/v1/creator/gifts/send",
                    headers={
                        **_auth(fan["token"]),
                        "Idempotency-Key": f"conc-{idx}-{uuid.uuid4()}",
                    },
                    json={"creator_id": creator["user_id"], "amount": 2_000},
                )
                return r.status_code

            statuses = await asyncio.gather(*(send_one(i) for i in range(40)))
            assert statuses.count(200) == 25
            assert statuses.count(422) == 15

            fan_bal = (
                await c_client.get("/api/v1/creator/wallet", headers=_auth(fan["token"]))
            ).json()["data"]["available_balance"]
            creator_bal = (
                await c_client.get("/api/v1/creator/wallet", headers=_auth(creator["token"]))
            ).json()["data"]["available_balance"]
            assert fan_bal == 0
            assert creator_bal == 50_000
            assert fan_bal + creator_bal == 50_000

        set_session_factory_override(None)
        await engine.dispose()
