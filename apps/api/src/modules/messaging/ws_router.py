import asyncio
import json
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from core_shared.auth_crypto import decode_access_token
from core_shared.database import get_session_factory
from core_shared.exceptions import UnauthorizedError
from core_shared.ws_manager import ws_manager
from modules.messaging.models import ConversationMember, UserPresence
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User

ws_router = APIRouter()


async def _authenticate_token(token: str) -> uuid.UUID | None:
    if not token:
        return None
    raw = token[7:].strip() if token.lower().startswith("bearer ") else token.strip()
    if not raw:
        return None
    try:
        claims = decode_access_token(raw)
    except UnauthorizedError:
        return None
    async with get_session_factory()() as session:
        user = (
            await session.execute(
                select(User.id).where(
                    User.id == claims.user_id,
                    User.deleted_at.is_(None),
                    User.status == "ACTIVE",
                )
            )
        ).scalar_one_or_none()
        return user


async def _set_presence_and_broadcast(user_id: uuid.UUID, *, is_online: bool) -> None:
    now = datetime.now(UTC)
    peer_ids: list[uuid.UUID] = []
    allow_presence = True
    async with get_session_factory()() as session:
        presence = (
            await session.execute(select(UserPresence).where(UserPresence.user_id == user_id))
        ).scalar_one_or_none()
        conn_count = ws_manager.active_connection_count(user_id)
        if presence is None:
            presence = UserPresence(
                user_id=user_id,
                status="ONLINE" if is_online else "OFFLINE",
                last_seen_at=now,
                active_connections=conn_count if is_online else 0,
                updated_at=now,
            )
            session.add(presence)
        else:
            presence.status = "ONLINE" if is_online else "OFFLINE"
            presence.last_seen_at = now
            presence.active_connections = conn_count if is_online else 0
            presence.updated_at = now
        await session.commit()

        show_map = await UsersFacade(session).get_show_online_map([user_id])
        allow_presence = show_map.get(user_id, True)
        if allow_presence:
            my_convs = (
                (
                    await session.execute(
                        select(ConversationMember.conversation_id).where(
                            ConversationMember.user_id == user_id,
                            ConversationMember.left_at.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if my_convs:
                peer_ids = list(
                    (
                        await session.execute(
                            select(ConversationMember.user_id)
                            .where(
                                ConversationMember.conversation_id.in_(my_convs),
                                ConversationMember.left_at.is_(None),
                                ConversationMember.user_id != user_id,
                            )
                            .distinct()
                        )
                    )
                    .scalars()
                    .all()
                )

    if allow_presence and peer_ids:
        await ws_manager.send_to_users(
            peer_ids,
            "user:online" if is_online else "user:offline",
            {"user_id": str(user_id), "is_online": is_online, "last_seen_at": now.isoformat()},
            sender_id=user_id,
        )


@ws_router.websocket("/ws/v1")
async def websocket_endpoint(
    websocket: WebSocket,
    ticket: str = Query(default=""),
    token: str = Query(default=""),
) -> None:
    """Cổng WebSocket Realtime xác thực bằng one-time ticket hoặc JWT Access Token."""
    user_id: uuid.UUID | None = None
    already_accepted = False

    if ticket:
        user_id = await ws_manager.consume_ws_ticket(ticket)
    elif token:
        user_id = await _authenticate_token(token)
    else:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header:
            user_id = await _authenticate_token(auth_header)

    # Nếu chưa có vé/header -> cho phép frame auth đầu tiên trong 5 giây (không lộ token qua URL)
    if user_id is None and not ticket and not token:
        await websocket.accept()
        already_accepted = True
        try:
            raw_auth = await asyncio.wait_for(websocket.receive_text(), timeout=5.0)
            parsed_auth = json.loads(raw_auth)
            auth_type = parsed_auth.get("event_type") or parsed_auth.get("type")
            auth_payload = parsed_auth.get("payload") or parsed_auth.get("data") or {}
            if auth_type == "auth":
                if isinstance(auth_payload.get("ticket"), str):
                    user_id = await ws_manager.consume_ws_ticket(auth_payload["ticket"])
                elif isinstance(parsed_auth.get("token"), str):
                    user_id = await _authenticate_token(parsed_auth["token"])
                elif isinstance(auth_payload.get("token"), str):
                    user_id = await _authenticate_token(auth_payload["token"])
        except Exception:
            user_id = None

    if user_id is None:
        await websocket.close(code=4001, reason="Unauthorized WebSocket session")
        return

    became_online = await ws_manager.connect(user_id, websocket, already_accepted=already_accepted)
    if became_online:
        await _set_presence_and_broadcast(user_id, is_online=True)

    # Gửi xác nhận kết nối theo unified envelope bên trong try để tránh lỗi khi client ngắt sớm
    ready_frame = ws_manager.build_event_envelope(
        "connection:ready",
        {
            "user_id": str(user_id),
            "active_connections": ws_manager.active_connection_count(user_id),
        },
        sender_id=user_id,
    )

    try:
        await websocket.send_text(json.dumps(ready_frame, default=str, ensure_ascii=False))
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode("utf-8")) > 65536:
                await websocket.close(code=1009, reason="Frame too large")
                break
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            ev_type = str(msg.get("event_type") or msg.get("type") or "")
            data = msg.get("payload") or msg.get("data") or {}
            await ws_manager.touch_presence(user_id)

            if ev_type == "ping":
                pong = ws_manager.build_event_envelope(
                    "pong", {"ts": datetime.now(UTC).isoformat()}
                )
                await websocket.send_text(json.dumps(pong, default=str, ensure_ascii=False))
                continue

            if ev_type in ("message:typing", "typing.start", "typing.stop"):
                conv_id_raw = msg.get("conversation_id") or data.get("conversation_id")
                if not conv_id_raw:
                    continue
                is_typing = (
                    bool(data.get("is_typing", True))
                    if ev_type == "message:typing"
                    else ev_type == "typing.start"
                )
                try:
                    conv_uuid = uuid.UUID(str(conv_id_raw))
                except ValueError:
                    continue

                async with get_session_factory()() as session:
                    is_member = (
                        await session.execute(
                            select(ConversationMember.user_id).where(
                                ConversationMember.conversation_id == conv_uuid,
                                ConversationMember.user_id == user_id,
                                ConversationMember.left_at.is_(None),
                            )
                        )
                    ).scalar_one_or_none()
                    if is_member is None:
                        continue
                    peer_ids = list(
                        (
                            await session.execute(
                                select(ConversationMember.user_id).where(
                                    ConversationMember.conversation_id == conv_uuid,
                                    ConversationMember.left_at.is_(None),
                                    ConversationMember.user_id != user_id,
                                )
                            )
                        )
                        .scalars()
                        .all()
                    )

                await ws_manager.send_to_users(
                    peer_ids,
                    "message:typing",
                    {
                        "conversation_id": str(conv_uuid),
                        "user_id": str(user_id),
                        "is_typing": is_typing,
                    },
                    conversation_id=conv_uuid,
                    sender_id=user_id,
                )
    except WebSocketDisconnect:
        pass
    finally:
        became_offline = ws_manager.disconnect(user_id, websocket)
        if became_offline:
            try:
                await asyncio.shield(ws_manager.clear_presence(user_id))
                await asyncio.shield(_set_presence_and_broadcast(user_id, is_online=False))
            except asyncio.CancelledError:
                pass
