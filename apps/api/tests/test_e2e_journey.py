import uuid
from datetime import UTC, datetime

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.email_sender import email_sender
from modules.social_feed.models import WatchEvent


async def _register_verified(client: AsyncClient, prefix: str) -> dict[str, str]:
    suffix = uuid.uuid4().hex[:8]
    email = f"{prefix}_{suffix}@example.com"
    username = f"{prefix}_{suffix}"
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": f"E2E {prefix}",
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
async def test_full_cross_phase_e2e_journey(client: AsyncClient, db_session: AsyncSession) -> None:
    """Kiểm thử tổng thể toàn bộ hành trình từ Phase 0 -> Phase 6."""
    # Phase 0: Observability
    assert (await client.get("/health/live")).status_code == 200
    assert (await client.get("/health/ready")).status_code == 200
    assert (await client.get("/metrics")).status_code == 200

    # Phase 1: Đăng ký 2 người dùng & Follow
    creator = await _register_verified(client, "e2e_cr")
    fan = await _register_verified(client, "e2e_fan")
    follow_res = await client.post(
        f"/api/v1/users/{creator['user_id']}/follow", headers=_auth(fan["token"])
    )
    assert follow_res.status_code == 200

    # Phase 2: Creative Studio tạo bản nháp project
    proj_res = await client.post(
        "/api/v1/studio/projects",
        headers=_auth(creator["token"]),
        json={
            "title": "E2E Video Highlight",
            "project_type": "VIDEO",
            "aspect_ratio": "9:16",
            "timeline_json": {"clips": [], "duration_ms": 15000},
        },
    )
    assert proj_res.status_code == 201

    # Phase 4: AI Agent đề xuất bài viết + HITL xác nhận tạo bài thật trên Social Feed
    ai_invoke = await client.post(
        "/api/v1/ai/agents/caption/invoke",
        headers=_auth(creator["token"]),
        json={
            "goal": "Chia sẻ hành trình sáng tạo nội dung số #vyro #creator",
            "context": {
                "post_type": "TEXT",
                "visibility": "PUBLIC",
                "caption": "Hành trình sáng tạo E2E trên VYRO #vyro #creator",
            },
            "propose_action": "PUBLISH_POST",
        },
    )
    assert ai_invoke.status_code == 200
    action_id = ai_invoke.json()["data"]["pending_actions"][0]["action_id"]
    confirm_res = await client.post(
        f"/api/v1/ai/actions/{action_id}/confirm",
        headers=_auth(creator["token"]),
        json={},
    )
    assert confirm_res.status_code == 200
    post_id = confirm_res.json()["data"]["result"]["post_id"]

    # Phase 1/2 Social interactions & Watch >= 3s
    assert (
        await client.post(f"/api/v1/posts/{post_id}/like", headers=_auth(fan["token"]))
    ).status_code == 200
    assert (
        await client.post(
            f"/api/v1/posts/{post_id}/comments",
            headers=_auth(fan["token"]),
            json={"content": "Video tuyệt vời quá!"},
        )
    ).status_code == 201
    db_session.add(
        WatchEvent(
            user_id=uuid.UUID(fan["user_id"]),
            post_id=uuid.UUID(post_id),
            watch_duration_ms=6500,
            watched_at=datetime.now(UTC),
        )
    )
    await db_session.commit()

    # Phase 3: Nhắn tin DM & kiểm tra thông báo
    conv_res = await client.post(
        "/api/v1/conversations",
        headers=_auth(fan["token"]),
        json={"conv_type": "DIRECT", "participant_ids": [creator["user_id"]]},
    )
    assert conv_res.status_code in (200, 201)
    conv_id = conv_res.json()["data"]["id"]
    msg_res = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth(fan["token"]),
        json={"client_msg_id": str(uuid.uuid4()), "message_type": "TEXT", "body": "Chào bạn!"},
    )
    assert msg_res.status_code in (200, 201)
    notif_res = await client.get("/api/v1/notifications", headers=_auth(creator["token"]))
    assert notif_res.status_code == 200
    assert len(notif_res.json()["data"]) >= 1

    # Phase 5: Creator Rollup + Ví & Quà tặng
    ov_res = await client.get(
        "/api/v1/creator/analytics/overview?range=7d", headers=_auth(creator["token"])
    )
    assert ov_res.status_code == 200
    assert ov_res.json()["data"]["summary"]["views"] == 1

    await client.post(
        "/api/v1/creator/wallet/topup",
        headers={**_auth(fan["token"]), "Idempotency-Key": f"e2e-top-{uuid.uuid4()}"},
        json={"amount": 50_000, "provider": "VNPAY_SANDBOX"},
    )
    gift_res = await client.post(
        "/api/v1/creator/gifts/send",
        headers={**_auth(fan["token"]), "Idempotency-Key": f"e2e-gift-{uuid.uuid4()}"},
        json={"creator_id": creator["user_id"], "amount": 20_000},
    )
    assert gift_res.status_code == 200

    # Phase 6: Two-Tower Recommendations & Commerce Order
    rec_res = await client.get(
        "/api/v1/recommendations/for-you?limit=10", headers=_auth(fan["token"])
    )
    assert rec_res.status_code == 200
    assert rec_res.json()["data"]["personalized"] is True
    assert any(it["post"]["id"] == post_id for it in rec_res.json()["data"]["items"])
