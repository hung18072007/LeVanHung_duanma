import uuid

from httpx import AsyncClient

from core_shared.email_sender import email_sender


async def _create_verified_user(
    client: AsyncClient, *, email: str, username: str, display_name: str
) -> tuple[str, uuid.UUID]:
    email_sender.sent_outbox.clear()
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "username": username,
            "display_name": display_name,
            "password": "StrongPass123",
        },
    )
    assert reg.status_code == 201
    uid = uuid.UUID(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200
    return str(ver.json()["data"]["access_token"]), uid


async def test_direct_and_group_messaging_idempotency_and_privacy(client: AsyncClient) -> None:
    tok_a, id_a = await _create_verified_user(
        client, email="m1@vyro.social", username="msg_alice", display_name="Msg Alice"
    )
    tok_b, id_b = await _create_verified_user(
        client, email="m2@vyro.social", username="msg_bob", display_name="Msg Bob"
    )
    tok_c, id_c = await _create_verified_user(
        client, email="m3@vyro.social", username="msg_carol", display_name="Msg Carol"
    )

    # 1. Bob cài đặt chỉ người theo dõi mới được nhắn tin -> Alice chưa follow bị chặn 403
    await client.patch(
        "/api/v1/users/me/privacy",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"who_can_message": "FOLLOWERS"},
    )
    denied = await client.post(
        "/api/v1/conversations",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"conv_type": "DIRECT", "participant_ids": [str(id_b)]},
    )
    assert denied.status_code == 403

    # Alice follow Bob -> tạo hội thoại 1-1 thành công & idempotent
    await client.post(f"/api/v1/users/{id_b}/follow", headers={"Authorization": f"Bearer {tok_a}"})
    c1 = await client.post(
        "/api/v1/conversations",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"conv_type": "DIRECT", "participant_ids": [str(id_b)]},
    )
    assert c1.status_code == 201
    conv_id = c1.json()["data"]["id"]

    c2 = await client.post(
        "/api/v1/conversations",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"conv_type": "DIRECT", "participant_ids": [str(id_a)]},
    )
    assert c2.json()["data"]["id"] == conv_id

    # 2. Gửi tin nhắn có client_msg_id chống trùng lặp
    client_msg_id = str(uuid.uuid4())
    m1 = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"client_msg_id": client_msg_id, "message_type": "TEXT", "body": "Chào Bob!"},
    )
    assert m1.status_code == 201
    msg_id = m1.json()["data"]["id"]

    m1_dup = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={"client_msg_id": client_msg_id, "message_type": "TEXT", "body": "Chào Bob!"},
    )
    assert m1_dup.json()["data"]["id"] == msg_id

    # Bob xem danh sách hội thoại thấy unread_count == 1 -> đánh dấu đã xem -> unread == 0
    inbox_b = await client.get(
        "/api/v1/conversations", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert inbox_b.json()["data"][0]["unread_count"] == 1

    read_res = await client.post(
        f"/api/v1/conversations/{conv_id}/read",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"message_id": msg_id},
    )
    assert read_res.status_code == 200

    inbox_b_after = await client.get(
        "/api/v1/conversations", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert inbox_b_after.json()["data"][0]["unread_count"] == 0

    # 3. Nhóm chat + Cấp vé WebSocket 1 lần
    await client.patch(
        "/api/v1/users/me/privacy",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"who_can_message": "EVERYONE"},
    )
    grp = await client.post(
        "/api/v1/conversations",
        headers={"Authorization": f"Bearer {tok_a}"},
        json={
            "conv_type": "GROUP",
            "title": "Team VYRO",
            "participant_ids": [str(id_b), str(id_c)],
        },
    )
    assert grp.status_code == 201
    assert len(grp.json()["data"]["members"]) == 3

    ws_t = await client.post("/api/v1/auth/ws-ticket", headers={"Authorization": f"Bearer {tok_a}"})
    assert ws_t.status_code == 200
    assert ws_t.json()["data"]["ticket"].startswith("wst_")

    # 4. Kiểm tra Notifications tự sinh từ sự kiện Follow trước đó của Alice -> Bob
    notif_b = await client.get(
        "/api/v1/notifications", headers={"Authorization": f"Bearer {tok_b}"}
    )
    assert notif_b.status_code == 200
    assert notif_b.json()["data"]["unread_count"] >= 1
    assert any(n["notif_type"] == "FOLLOW" for n in notif_b.json()["data"]["items"])

    mark = await client.post(
        "/api/v1/notifications/mark-read",
        headers={"Authorization": f"Bearer {tok_b}"},
        json={"mark_all": True},
    )
    assert mark.status_code == 200
    assert mark.json()["data"]["unread_count"] == 0
