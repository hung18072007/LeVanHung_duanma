import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.email_sender import email_sender
from modules.social_feed.models import WatchEvent


async def _register_verified_user(client: AsyncClient, prefix: str) -> dict[str, str]:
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
async def test_two_tower_recommendations_and_privacy_toggle(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    creator = await _register_verified_user(client, "rec_creator")
    viewer = await _register_verified_user(client, "rec_viewer")

    # Tạo 3 bài đăng khác chủ đề
    p_cook = (
        await client.post(
            "/api/v1/posts",
            headers=_auth(creator["token"]),
            json={
                "post_type": "TEXT",
                "caption": "Công thức nấu phở bò gia truyền #amthuc #nauan",
                "visibility": "PUBLIC",
            },
        )
    ).json()["data"]
    p_code_1 = (
        await client.post(
            "/api/v1/posts",
            headers=_auth(creator["token"]),
            json={
                "post_type": "TEXT",
                "caption": "Hướng dẫn FastAPI Python Docker cho backend #coding #python",
                "visibility": "PUBLIC",
            },
        )
    ).json()["data"]
    p_code_2 = (
        await client.post(
            "/api/v1/posts",
            headers=_auth(creator["token"]),
            json={
                "post_type": "TEXT",
                "caption": "Mẹo tối ưu Python và PostgreSQL backend #coding #python",
                "visibility": "PUBLIC",
            },
        )
    ).json()["data"]

    # Viewer thích & xem bài lập trình p_code_1
    await client.post(f"/api/v1/posts/{p_code_1['id']}/like", headers=_auth(viewer["token"]))
    db_session.add(
        WatchEvent(
            user_id=uuid.UUID(viewer["user_id"]),
            post_id=uuid.UUID(p_code_1["id"]),
            watch_duration_ms=9000,
            watched_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    # Rebuild profile và lấy Two-Tower Feed
    reb = await client.post("/api/v1/recommendations/rebuild", headers=_auth(viewer["token"]))
    assert reb.status_code == 200
    assert reb.json()["data"]["signal_count"] == 1

    rec_res = await client.get(
        "/api/v1/recommendations/for-you?limit=10", headers=_auth(viewer["token"])
    )
    assert rec_res.status_code == 200
    rec_data = rec_res.json()["data"]
    assert rec_data["personalized"] is True
    ids_in_order = [item["post"]["id"] for item in rec_data["items"]]
    assert ids_in_order.index(p_code_2["id"]) < ids_in_order.index(p_cook["id"])

    # Tắt allow_personalized_feed -> fallback non-personalized
    await client.patch(
        "/api/v1/users/me/privacy",
        headers=_auth(viewer["token"]),
        json={"allow_personalized_feed": False},
    )
    rec_off = await client.get(
        "/api/v1/recommendations/for-you?limit=10", headers=_auth(viewer["token"])
    )
    assert rec_off.status_code == 200
    assert rec_off.json()["data"]["personalized"] is False


@pytest.mark.asyncio
async def test_commerce_checkout_with_affiliate_commission_and_fulfill(
    client: AsyncClient,
) -> None:
    merchant = await _register_verified_user(client, "merchant")
    affiliate = await _register_verified_user(client, "affiliate")
    buyer = await _register_verified_user(client, "buyer")

    # Merchant tạo sản phẩm 100.000 VND
    prod = (
        await client.post(
            "/api/v1/commerce/products",
            headers=_auth(merchant["token"]),
            json={
                "title": "Micro Thu Âm Studio",
                "price_amount": 100_000,
                "external_or_shop_url": "https://shop.vyro.local/mic",
            },
        )
    ).json()["data"]

    # Affiliate tạo bài review và gắn thẻ sản phẩm của Merchant
    aff_post = (
        await client.post(
            "/api/v1/posts",
            headers=_auth(affiliate["token"]),
            json={
                "post_type": "TEXT",
                "caption": "Review Micro thu âm siêu trong #review",
                "visibility": "PUBLIC",
            },
        )
    ).json()["data"]
    tag_res = await client.post(
        f"/api/v1/posts/{aff_post['id']}/product-tags",
        headers=_auth(affiliate["token"]),
        json={"product_id": prod["id"]},
    )
    assert tag_res.status_code == 200

    # Buyer nạp 150.000 VND vào Ví
    await client.post(
        "/api/v1/creator/wallet/topup",
        headers={**_auth(buyer["token"]), "Idempotency-Key": f"b-top-{uuid.uuid4()}"},
        json={"amount": 150_000, "provider": "MOMO_SANDBOX"},
    )

    # Buyer đặt mua qua bài đăng Affiliate (gửi lặp 2 lần cùng Idempotency-Key không trừ đúp)
    order_key = f"ord-{uuid.uuid4()}"
    for _ in range(2):
        ord_res = await client.post(
            "/api/v1/commerce/orders",
            headers={**_auth(buyer["token"]), "Idempotency-Key": order_key},
            json={
                "product_id": prod["id"],
                "quantity": 1,
                "post_id": aff_post["id"],
                "shipping_address": "Hà Nội, Việt Nam",
            },
        )
        assert ord_res.status_code == 200, ord_res.text

    order = ord_res.json()["data"]
    assert order["status"] == "PAID"
    assert order["affiliate_creator_id"] == affiliate["user_id"]
    assert order["affiliate_commission"] == 10_000

    # Kiểm tra bảo toàn số dư 3 bên: Buyer 50k, Merchant 90k, Affiliate 10k
    buyer_bal = (await client.get("/api/v1/creator/wallet", headers=_auth(buyer["token"]))).json()[
        "data"
    ]["available_balance"]
    merchant_bal = (
        await client.get("/api/v1/creator/wallet", headers=_auth(merchant["token"]))
    ).json()["data"]["available_balance"]
    aff_bal = (
        await client.get("/api/v1/creator/wallet", headers=_auth(affiliate["token"]))
    ).json()["data"]["available_balance"]
    assert buyer_bal == 50_000
    assert merchant_bal == 90_000
    assert aff_bal == 10_000
    assert buyer_bal + merchant_bal + aff_bal == 150_000

    # Merchant xác nhận hoàn thành đơn hàng
    fulfill = await client.patch(
        f"/api/v1/commerce/orders/{order['id']}/fulfill",
        headers=_auth(merchant["token"]),
    )
    assert fulfill.status_code == 200
    assert fulfill.json()["data"]["status"] == "FULFILLED"
