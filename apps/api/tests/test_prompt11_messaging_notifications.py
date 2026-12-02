import base64
import uuid
from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import (
    Base,
    create_engine_and_sessionmaker,
    get_db_session,
    set_session_factory_override,
)
from core_shared.email_sender import email_sender
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.ws_manager import WebSocketManager
from main import create_app
from modules.messaging.models import MessageEdit, MessageReadReceipt, UserPresence
from modules.notifications.handlers import register_notification_handlers
from modules.notifications.models import DeviceSubscription, NotificationDelivery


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
            "password": "StrongPass123!",
        },
    )
    assert reg.status_code == 201
    uid = uuid.UUID(reg.json()["data"]["user_id"])
    otp = email_sender.sent_outbox[-1].code
    assert otp is not None
    ver = await client.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
    assert ver.status_code == 200
    return str(ver.json()["data"]["access_token"]), uid


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _upload_ready_media(
    client: AsyncClient,
    db_session: AsyncSession,
    token: str,
    *,
    media_kind: str,
    filename: str,
    mime: str,
    content: bytes,
    visibility: str = "PUBLIC",
) -> uuid.UUID:
    init_res = await client.post(
        "/api/v1/media/uploads/init",
        headers=_auth(token),
        json={
            "media_kind": media_kind,
            "filename": filename,
            "declared_mime": mime,
            "size_bytes": len(content),
            "visibility": visibility,
        },
    )
    assert init_res.status_code == 201, init_res.text
    media_id = uuid.UUID(init_res.json()["data"]["media_id"])
    put_res = await client.put(
        f"/api/v1/media/uploads/{media_id}/chunks/1",
        headers=_auth(token),
        content=content,
    )
    assert put_res.status_code == 200, put_res.text
    etag = put_res.json()["data"]["etag"]
    comp_res = await client.post(
        f"/api/v1/media/uploads/{media_id}/complete",
        headers=_auth(token),
        json={"parts": [{"part_number": 1, "etag": etag}]},
    )
    assert comp_res.status_code in (200, 202), comp_res.text
    from modules.media_pipeline.processor import process_media_asset

    await process_media_asset(db_session, media_id)
    status_res = await client.get(f"/api/v1/media/{media_id}/status", headers=_auth(token))
    assert status_res.status_code == 200
    assert status_res.json()["data"]["status"] == "READY"
    return media_id


async def test_messaging_conversations_groups_edits_reactions_pins_and_receipts(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    tok_a, id_a = await _create_verified_user(
        client, email="p11_a@vyro.social", username="p11_alice", display_name="P11 Alice"
    )
    tok_b, id_b = await _create_verified_user(
        client, email="p11_b@vyro.social", username="p11_bob", display_name="P11 Bob"
    )
    tok_c, id_c = await _create_verified_user(
        client, email="p11_c@vyro.social", username="p11_carol", display_name="P11 Carol"
    )
    tok_outsider, _ = await _create_verified_user(
        client, email="p11_out@vyro.social", username="p11_outsider", display_name="Outsider"
    )

    # 1. Tạo nhóm chat & xác minh phân quyền quản trị nhóm
    grp_res = await client.post(
        "/api/v1/conversations",
        headers=_auth(tok_a),
        json={
            "conv_type": "GROUP",
            "title": "Team Messaging VYRO",
            "participant_ids": [str(id_b)],
        },
    )
    assert grp_res.status_code == 201
    grp_id = grp_res.json()["data"]["id"]

    # Outsider bị chặn truy cập hội thoại
    outsider_get = await client.get(f"/api/v1/conversations/{grp_id}", headers=_auth(tok_outsider))
    assert outsider_get.status_code == 403

    # Member thường (Bob) không được thêm thành viên
    denied_add = await client.post(
        f"/api/v1/conversations/{grp_id}/members",
        headers=_auth(tok_b),
        json={"user_ids": [str(id_c)]},
    )
    assert denied_add.status_code == 403

    # Owner (Alice) thêm Carol + pin + đổi tên nhóm -> Carol nhận thông báo GROUP_INVITE
    add_res = await client.post(
        f"/api/v1/conversations/{grp_id}/members",
        headers=_auth(tok_a),
        json={"user_ids": [str(id_c)]},
    )
    assert add_res.status_code == 200
    assert len(add_res.json()["data"]["members"]) == 3

    notif_c = await client.get(
        "/api/v1/notifications?notif_type=GROUP_INVITE", headers=_auth(tok_c)
    )
    assert notif_c.status_code == 200
    assert len(notif_c.json()["data"]["items"]) >= 1

    upd_grp = await client.patch(
        f"/api/v1/conversations/{grp_id}",
        headers=_auth(tok_a),
        json={"title": "VYRO Core Team", "is_pinned": True},
    )
    assert upd_grp.status_code == 200
    assert upd_grp.json()["data"]["title"] == "VYRO Core Team"
    assert upd_grp.json()["data"]["is_pinned"] is True

    # Tìm kiếm hội thoại & archive
    search_conv = await client.get("/api/v1/conversations?q=Core", headers=_auth(tok_a))
    assert len(search_conv.json()["data"]) == 1

    # 2. Gửi 3 tin nhắn -> kiểm tra DELIVERED -> READ -> receipts không trùng lặp
    m1_res = await client.post(
        f"/api/v1/conversations/{grp_id}/messages",
        headers=_auth(tok_a),
        json={"client_msg_id": str(uuid.uuid4()), "message_type": "TEXT", "body": "Tin nhắn 1"},
    )
    assert m1_res.status_code == 201
    m1_id = m1_res.json()["data"]["id"]

    # Carol mark delivered từ thiết bị mobile & desktop -> read_receipt chỉ 1 row
    deliv_res = await client.post(
        f"/api/v1/conversations/{grp_id}/delivered",
        headers=_auth(tok_c),
        json={"message_ids": [m1_id], "device_id": "carol-ios"},
    )
    assert deliv_res.status_code == 200
    assert deliv_res.json()["data"]["delivered_count"] == 1

    # Bob mark read từ web
    read_res = await client.post(
        f"/api/v1/messages/{m1_id}/read",
        headers=_auth(tok_b),
        json={"device_id": "bob-web"},
    )
    assert read_res.status_code == 200
    # Gọi lặp lại không tạo bản ghi trùng
    read_dup = await client.post(
        f"/api/v1/messages/{m1_id}/read",
        headers=_auth(tok_b),
        json={"device_id": "bob-web-2"},
    )
    assert read_dup.status_code == 200

    receipts_db = (
        (
            await db_session.execute(
                select(MessageReadReceipt).where(
                    MessageReadReceipt.message_id == uuid.UUID(m1_id),
                    MessageReadReceipt.user_id == id_b,
                )
            )
        )
        .scalars()
        .all()
    )
    assert len(receipts_db) == 1
    receipts_api = await client.get(f"/api/v1/messages/{m1_id}/receipts", headers=_auth(tok_a))
    assert receipts_api.status_code == 200
    assert len(receipts_api.json()["data"]) == 2

    # 3. Edit message (Alice sửa, Bob bị chặn 403), ghi lịch sử MessageEdit
    forbidden_edit = await client.patch(
        f"/api/v1/messages/{m1_id}",
        headers=_auth(tok_b),
        json={"body": "Hack sửa"},
    )
    assert forbidden_edit.status_code == 403

    edit_res = await client.patch(
        f"/api/v1/messages/{m1_id}",
        headers=_auth(tok_a),
        json={"body": "Tin nhắn 1 (đã sửa)"},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["data"]["body"] == "Tin nhắn 1 (đã sửa)"
    assert edit_res.json()["data"]["edited_at"] is not None

    edits_db = (
        (
            await db_session.execute(
                select(MessageEdit).where(MessageEdit.message_id == uuid.UUID(m1_id))
            )
        )
        .scalars()
        .all()
    )
    assert len(edits_db) == 1
    assert edits_db[0].previous_body == "Tin nhắn 1"

    # 4. Reaction, Pin, Reply, Search messages & Cursor pagination
    react_res = await client.post(
        f"/api/v1/messages/{m1_id}/reactions",
        headers=_auth(tok_b),
        json={"emoji": "🔥"},
    )
    assert react_res.status_code == 200
    assert react_res.json()["data"]["reactions"][0]["emoji"] == "🔥"

    pin_res = await client.post(f"/api/v1/messages/{m1_id}/pin", headers=_auth(tok_b))
    assert pin_res.status_code == 200
    assert pin_res.json()["data"]["is_pinned"] is True

    m2_res = await client.post(
        f"/api/v1/conversations/{grp_id}/messages",
        headers=_auth(tok_b),
        json={
            "client_msg_id": str(uuid.uuid4()),
            "message_type": "TEXT",
            "body": "Phản hồi cho tin 1",
            "reply_to_message_id": m1_id,
        },
    )
    assert m2_res.status_code == 201
    m2_id = m2_res.json()["data"]["id"]
    assert m2_res.json()["data"]["reply_to"]["id"] == m1_id

    page_older = await client.get(
        f"/api/v1/conversations/{grp_id}/messages?limit=1&before_id={m2_id}",
        headers=_auth(tok_a),
    )
    assert page_older.status_code == 200
    assert len(page_older.json()["data"]) == 1
    assert page_older.json()["data"][0]["id"] == m1_id

    search_msg = await client.get(
        f"/api/v1/conversations/{grp_id}/messages/search?q=Phản+hồi",
        headers=_auth(tok_a),
    )
    assert search_msg.status_code == 200
    assert len(search_msg.json()["data"]) == 1

    # 5. Xóa cho riêng tôi vs Thu hồi
    del_me = await client.delete(f"/api/v1/messages/{m2_id}?scope=for_me", headers=_auth(tok_c))
    assert del_me.status_code == 200
    msgs_c = await client.get(f"/api/v1/conversations/{grp_id}/messages", headers=_auth(tok_c))
    assert all(m["id"] != m2_id for m in msgs_c.json()["data"])

    unsend_denied = await client.delete(
        f"/api/v1/messages/{m2_id}?scope=unsend", headers=_auth(tok_c)
    )
    assert unsend_denied.status_code == 403

    unsend_ok = await client.delete(f"/api/v1/messages/{m1_id}?scope=unsend", headers=_auth(tok_a))
    assert unsend_ok.status_code == 200
    msgs_a = await client.get(f"/api/v1/conversations/{grp_id}/messages", headers=_auth(tok_a))
    target_m1 = next(m for m in msgs_a.json()["data"] if m["id"] == m1_id)
    assert target_m1["unsent_at"] is not None
    assert target_m1["body"] == ""

    # 6. Chuyển quyền Owner & Rời nhóm
    transfer = await client.patch(
        f"/api/v1/conversations/{grp_id}",
        headers=_auth(tok_a),
        json={"transfer_owner_to_user_id": str(id_b)},
    )
    assert transfer.status_code == 200
    bob_member = next(m for m in transfer.json()["data"]["members"] if m["user_id"] == str(id_b))
    assert bob_member["member_role"] == "OWNER"

    leave_c = await client.delete(
        f"/api/v1/conversations/{grp_id}/members/{id_c}", headers=_auth(tok_c)
    )
    assert leave_c.status_code == 200
    carol_after_leave = await client.get(f"/api/v1/conversations/{grp_id}", headers=_auth(tok_c))
    assert carol_after_leave.status_code == 403


async def test_messaging_voice_document_acl_and_rate_limiting(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    tok_a, _ = await _create_verified_user(
        client, email="p11_att_a@vyro.social", username="p11_att_a", display_name="Att Alice"
    )
    tok_b, id_b = await _create_verified_user(
        client, email="p11_att_b@vyro.social", username="p11_att_b", display_name="Att Bob"
    )
    tok_out, _ = await _create_verified_user(
        client, email="p11_att_o@vyro.social", username="p11_att_o", display_name="Att Out"
    )

    # Tệp nguy hiểm (.exe / HTML script) phải bị từ chối ở Media Pipeline
    bad_exe = await client.post(
        "/api/v1/media/uploads/init",
        headers=_auth(tok_a),
        json={
            "media_kind": "DOCUMENT",
            "filename": "payload.exe",
            "declared_mime": "application/pdf",
            "size_bytes": 128,
        },
    )
    assert bad_exe.status_code == 415

    # Upload Voice (AUDIO OGG) & Private Document (PDF)
    ogg_bytes = b"OggS" + b"\x00" * 64
    voice_id = await _upload_ready_media(
        client,
        db_session,
        tok_a,
        media_kind="AUDIO",
        filename="voice_note.ogg",
        mime="audio/ogg",
        content=ogg_bytes,
    )
    pdf_bytes = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n"
    doc_id = await _upload_ready_media(
        client,
        db_session,
        tok_a,
        media_kind="DOCUMENT",
        filename="spec.pdf",
        mime="application/pdf",
        content=pdf_bytes,
        visibility="PRIVATE",
    )

    conv_res = await client.post(
        "/api/v1/conversations",
        headers=_auth(tok_a),
        json={"conv_type": "DIRECT", "participant_ids": [str(id_b)]},
    )
    conv_id = conv_res.json()["data"]["id"]

    voice_msg = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth(tok_a),
        json={
            "client_msg_id": str(uuid.uuid4()),
            "message_type": "VOICE",
            "body": "",
            "attachment_media_ids": [str(voice_id)],
        },
    )
    assert voice_msg.status_code == 201
    assert voice_msg.json()["data"]["attachments"][0]["attachment_kind"] == "VOICE"

    doc_msg = await client.post(
        f"/api/v1/conversations/{conv_id}/messages",
        headers=_auth(tok_a),
        json={
            "client_msg_id": str(uuid.uuid4()),
            "message_type": "FILE",
            "body": "spec.pdf",
            "attachment_media_ids": [str(doc_id)],
        },
    )
    assert doc_msg.status_code == 201

    # Bob (thành viên hội thoại) truy cập được private attachment, Outsider bị chặn 403
    bob_dl = await client.get(f"/api/v1/media/{doc_id}/private/original", headers=_auth(tok_b))
    assert bob_dl.status_code == 200
    out_dl = await client.get(f"/api/v1/media/{doc_id}/private/original", headers=_auth(tok_out))
    assert out_dl.status_code == 403

    # Kiểm tra Rate Limiting gửi tin nhắn (tắt fake_redis để dùng Sliding Window thật in-memory)
    from core_shared import redis_client

    monkeypatch.setattr(redis_client, "_redis_pool", None)
    monkeypatch.setattr("main.init_redis", AsyncMock(return_value=None))
    monkeypatch.setattr("main.close_redis", AsyncMock(return_value=None))
    monkeypatch.setenv("MESSAGING_RATE_LIMIT_PER_MINUTE", "2")
    get_settings.cache_clear()
    try:
        r1 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=_auth(tok_b),
            json={"client_msg_id": str(uuid.uuid4()), "message_type": "TEXT", "body": "spam 1"},
        )
        r2 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=_auth(tok_b),
            json={"client_msg_id": str(uuid.uuid4()), "message_type": "TEXT", "body": "spam 2"},
        )
        r3 = await client.post(
            f"/api/v1/conversations/{conv_id}/messages",
            headers=_auth(tok_b),
            json={"client_msg_id": str(uuid.uuid4()), "message_type": "TEXT", "body": "spam 3"},
        )
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r3.status_code == 429
    finally:
        monkeypatch.delenv("MESSAGING_RATE_LIMIT_PER_MINUTE", raising=False)
        get_settings.cache_clear()


async def test_notifications_mentions_preferences_and_web_push(
    client: AsyncClient, db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    tok_a, _ = await _create_verified_user(
        client, email="p11_na@vyro.social", username="p11_na", display_name="Notif A"
    )
    tok_b, id_b = await _create_verified_user(
        client, email="p11_nb@vyro.social", username="p11_nb", display_name="Notif B"
    )
    tok_c, id_c = await _create_verified_user(
        client, email="p11_nc@vyro.social", username="p11_nc", display_name="Notif C"
    )

    # 1. Tạo bài viết bởi A, B bình luận có nhắc tên @p11_nc -> C nhận COMMENT_MENTION
    post_res = await client.post(
        "/api/v1/posts",
        headers=_auth(tok_a),
        json={"post_type": "TEXT", "caption": "Bài test mention", "visibility": "PUBLIC"},
    )
    assert post_res.status_code == 201
    post_id = post_res.json()["data"]["id"]

    cmt_res = await client.post(
        f"/api/v1/posts/{post_id}/comments",
        headers=_auth(tok_b),
        json={"content": "Gọi @p11_nc vào xem bài này nhé!"},
    )
    assert cmt_res.status_code == 201

    notif_c = await client.get(
        "/api/v1/notifications?notif_type=COMMENT_MENTION", headers=_auth(tok_c)
    )
    assert notif_c.status_code == 200
    assert len(notif_c.json()["data"]["items"]) == 1
    mention_notif_id = notif_c.json()["data"]["items"][0]["id"]

    # Kiểm tra unread-count, đánh dấu 1 thông báo, xóa thông báo
    cnt_res = await client.get("/api/v1/notifications/unread-count", headers=_auth(tok_c))
    assert cnt_res.json()["data"]["unread_count"] == 1
    mark_one = await client.post(
        f"/api/v1/notifications/{mention_notif_id}/read", headers=_auth(tok_c)
    )
    assert mark_one.json()["data"]["unread_count"] == 0
    del_res = await client.delete(f"/api/v1/notifications/{mention_notif_id}", headers=_auth(tok_c))
    assert del_res.status_code == 200
    assert del_res.json()["data"]["deleted"] is True

    # 2. AI Agent Result & Account Security Event notifications
    await event_bus.publish(
        DomainEvent(
            event_name="ai_agent.task_finished",
            payload={
                "user_id": str(id_b),
                "task_id": str(uuid.uuid4()),
                "status": "COMPLETED",
                "title": "Chuẩn bị nội dung",
            },
        )
    )
    ai_notifs = await client.get(
        "/api/v1/notifications?notif_type=AI_AGENT_RESULT", headers=_auth(tok_b)
    )
    assert len(ai_notifs.json()["data"]["items"]) == 1

    # 3. Preferences tắt POST_LIKE -> Alice không nhận khi tắt
    upd_pref = await client.patch(
        "/api/v1/notification-preferences",
        headers=_auth(tok_c),
        json={"type_settings": {"FOLLOW": False}},
    )
    assert upd_pref.status_code == 200
    assert upd_pref.json()["data"]["type_settings"]["FOLLOW"] is False

    await client.post(f"/api/v1/users/{id_c}/follow", headers=_auth(tok_b))
    c_follows = await client.get("/api/v1/notifications?notif_type=FOLLOW", headers=_auth(tok_c))
    assert len(c_follows.json()["data"]["items"]) == 0

    # 4. Web Push Subscription + RFC 8291 encryption + auto-revoke khi Push Service trả 410 Gone
    vapid_priv = ec.generate_private_key(ec.SECP256R1())
    vapid_priv_pem = vapid_priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
    vapid_pub_b64 = (
        base64.urlsafe_b64encode(
            vapid_priv.public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
            )
        )
        .rstrip(b"=")
        .decode("ascii")
    )

    ua_priv = ec.generate_private_key(ec.SECP256R1())
    ua_pub_b64 = (
        base64.urlsafe_b64encode(
            ua_priv.public_key().public_bytes(
                serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
            )
        )
        .rstrip(b"=")
        .decode("ascii")
    )
    auth_b64 = base64.urlsafe_b64encode(b"1234567890123456").rstrip(b"=").decode("ascii")

    sub_res = await client.post(
        "/api/v1/notifications/push/subscribe",
        headers=_auth(tok_b),
        json={
            "endpoint": "https://fcm.googleapis.com/fcm/send/test-sub-1",
            "keys": {"p256dh": ua_pub_b64, "auth": auth_b64},
            "device_label": "Chrome Windows",
        },
    )
    assert sub_res.status_code == 201

    monkeypatch.setenv("VAPID_PUBLIC_KEY", vapid_pub_b64)
    monkeypatch.setenv("VAPID_PRIVATE_KEY", vapid_priv_pem)
    get_settings.cache_clear()
    try:
        vapid_check = await client.get("/api/v1/notifications/push/vapid-key", headers=_auth(tok_b))
        assert vapid_check.json()["data"]["configured"] is True

        mock_http_res = MagicMock()
        mock_http_res.status_code = 410
        mock_http_res.text = "Gone"
        with patch(
            "modules.notifications.push_service.WebPushSender._post_push",
            new=AsyncMock(return_value=mock_http_res),
        ):
            follow_r = await client.post(f"/api/v1/users/{id_b}/follow", headers=_auth(tok_a))
            assert follow_r.status_code in (200, 201), follow_r.text

        db_session.expire_all()
        sub_row = (
            await db_session.execute(
                select(DeviceSubscription).where(DeviceSubscription.user_id == id_b)
            )
        ).scalar_one()
        assert sub_row.is_active is False
        assert sub_row.revoked_at is not None

        deliv_row = (
            await db_session.execute(
                select(NotificationDelivery).where(
                    NotificationDelivery.subscription_id == sub_row.id,
                    NotificationDelivery.channel == "WEB_PUSH",
                )
            )
        ).scalar_one()
        assert deliv_row.status == "REVOKED"
    finally:
        monkeypatch.delenv("VAPID_PUBLIC_KEY", raising=False)
        monkeypatch.delenv("VAPID_PRIVATE_KEY", raising=False)
        get_settings.cache_clear()


@pytest.fixture
def sync_ws_test_client(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    from core_shared import redis_client

    db_file = tmp_path / "ws_e2e.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", db_url)
    get_settings.cache_clear()
    engine, session_factory = create_engine_and_sessionmaker(db_url)
    set_session_factory_override(session_factory)
    monkeypatch.setattr(redis_client, "_redis_pool", None)
    monkeypatch.setattr("main.init_redis", AsyncMock(return_value=None))
    monkeypatch.setattr("main.close_redis", AsyncMock(return_value=None))

    import asyncio

    async def _init() -> None:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    asyncio.run(_init())
    register_notification_handlers()

    app = create_app()

    async def _override_db():
        async with session_factory() as s:
            yield s

    app.dependency_overrides[get_db_session] = _override_db
    with TestClient(app) as tc:
        yield tc

    set_session_factory_override(None)
    asyncio.run(engine.dispose())
    get_settings.cache_clear()


def test_websocket_auth_presence_typing_membership_and_dedup(
    sync_ws_test_client: TestClient,
) -> None:
    tc = sync_ws_test_client

    def _register_sync(email: str, username: str) -> tuple[str, str]:
        email_sender.sent_outbox.clear()
        r = tc.post(
            "/api/v1/auth/register",
            json={
                "email": email,
                "username": username,
                "display_name": username,
                "password": "StrongPass123!",
            },
        )
        assert r.status_code == 201
        uid = r.json()["data"]["user_id"]
        otp = email_sender.sent_outbox[-1].code
        v = tc.post("/api/v1/auth/verify-email", json={"email": email, "token": otp})
        assert v.status_code == 200
        return v.json()["data"]["access_token"], uid

    tok_a, id_a = _register_sync("ws_a@vyro.social", "ws_alice")
    tok_b, id_b = _register_sync("ws_b@vyro.social", "ws_bob")
    tok_c, _ = _register_sync("ws_c@vyro.social", "ws_outsider")

    conv = tc.post(
        "/api/v1/conversations",
        headers=_auth(tok_a),
        json={"conv_type": "DIRECT", "participant_ids": [id_b]},
    ).json()["data"]
    conv_id = conv["id"]

    from starlette.websockets import WebSocketDisconnect

    # 1. Invalid ticket đóng với 4001
    with pytest.raises(WebSocketDisconnect), tc.websocket_connect("/ws/v1?ticket=invalid_ticket"):
        pass

    # 2. Ticket auth + Access Token auth cùng kết nối -> presence ONLINE -> ping/pong -> typing
    ticket_a = tc.post("/api/v1/auth/ws-ticket", headers=_auth(tok_a)).json()["data"]["ticket"]
    with tc.websocket_connect(f"/ws/v1?ticket={ticket_a}") as ws_a:
        ready_a = ws_a.receive_json()
        assert ready_a["event_type"] == "connection:ready"
        assert "event_id" in ready_a

        # Bob kết nối bằng JWT Access Token trong header
        with tc.websocket_connect("/ws/v1", headers=_auth(tok_b)) as ws_b:
            ready_b = ws_b.receive_json()
            assert ready_b["event_type"] == "connection:ready"

            # Alice nhận sự kiện user:online của Bob
            ev_online = ws_a.receive_json()
            assert ev_online["event_type"] == "user:online"
            assert ev_online["payload"]["user_id"] == id_b

            # Ping/Pong
            ws_a.send_json({"event_type": "ping", "payload": {}})
            pong = ws_a.receive_json()
            assert pong["event_type"] == "pong"

            # Typing từ Alice -> Bob nhận message:typing
            ws_a.send_json(
                {
                    "event_type": "message:typing",
                    "conversation_id": conv_id,
                    "payload": {"conversation_id": conv_id, "is_typing": True},
                }
            )
            typing_ev = ws_b.receive_json()
            assert typing_ev["event_type"] == "message:typing"
            assert typing_ev["payload"]["is_typing"] is True

            # Outsider không thuộc hội thoại gửi typing -> Bob KHÔNG nhận
            with tc.websocket_connect("/ws/v1", headers=_auth(tok_c)) as ws_c:
                ws_c.receive_json()  # connection:ready
                ws_c.send_json(
                    {
                        "event_type": "message:typing",
                        "conversation_id": conv_id,
                        "payload": {"conversation_id": conv_id, "is_typing": True},
                    }
                )
                # Gửi tin nhắn thật từ Alice để xác minh ws_b nhận message:new
                # (không nhận typing của outsider)
                send_res = tc.post(
                    f"/api/v1/conversations/{conv_id}/messages",
                    headers=_auth(tok_a),
                    json={
                        "client_msg_id": str(uuid.uuid4()),
                        "message_type": "TEXT",
                        "body": "Hello realtime!",
                    },
                )
                assert send_res.status_code == 201
                msg_ev = ws_b.receive_json()
                assert msg_ev["event_type"] == "message:new"
                assert msg_ev["payload"]["body"] == "Hello realtime!"

                # Alice (thiết bị của người gửi) cũng nhận đồng bộ message:new
                ev_msg_a = ws_a.receive_json()
                assert ev_msg_a["event_type"] == "message:new"

            # Đóng ws_b trước khi ExitStack của TestClient gọi cs.cancel()
            ws_b.close(1000)
            ev_offline = ws_a.receive_json()
            assert ev_offline["event_type"] == "user:offline"
            assert ev_offline["payload"]["user_id"] == id_b

    # 3. Kiểm tra UserPresence đã lưu vào DB
    import asyncio

    from core_shared.database import get_session_factory

    async def _check_presence() -> UserPresence | None:
        async with get_session_factory()() as s:
            return (
                await s.execute(select(UserPresence).where(UserPresence.user_id == uuid.UUID(id_b)))
            ).scalar_one_or_none()

    pres = asyncio.run(_check_presence())
    assert pres is not None
    assert pres.status == "OFFLINE"

    # 4. Kiểm tra deduplication event_id trên WebSocketManager
    mgr = WebSocketManager()
    uid = uuid.uuid4()
    assert mgr._mark_event_seen(uid, "evt-1") is True
    assert mgr._mark_event_seen(uid, "evt-1") is False
