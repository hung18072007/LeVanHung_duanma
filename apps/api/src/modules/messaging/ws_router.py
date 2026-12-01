import json
import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from core_shared.database import create_engine_and_sessionmaker
from core_shared.ws_manager import ws_manager
from modules.messaging.models import ConversationMember

ws_router = APIRouter()


@ws_router.websocket("/ws/v1")
async def websocket_endpoint(websocket: WebSocket, ticket: str = Query(default="")) -> None:
    """Cổng WebSocket Realtime xác thực bằng vé 1 lần (ticket)."""
    user_id = await ws_manager.consume_ws_ticket(ticket)
    if user_id is None:
        await websocket.close(code=4001, reason="Invalid or expired ticket")
        return

    await ws_manager.connect(user_id, websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            if len(raw.encode("utf-8")) > 65536:
                await websocket.close(code=1009, reason="Frame too large")
                break
            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                continue

            ev_type = msg.get("type")
            data = msg.get("data") or {}
            await ws_manager.touch_presence(user_id)

            if ev_type == "ping":
                await websocket.send_text(json.dumps({"type": "pong", "data": {}}))
            elif ev_type in ("typing.start", "typing.stop"):
                conv_id_str = data.get("conversation_id")
                if conv_id_str:
                    try:
                        conv_uuid = uuid.UUID(str(conv_id_str))
                        engine, factory = create_engine_and_sessionmaker()
                        try:
                            async with factory() as session:
                                peer_ids = (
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
                        finally:
                            await engine.dispose()
                        for pid in peer_ids:
                            await ws_manager.send_to_user(
                                pid,
                                ev_type,
                                {"conversation_id": str(conv_uuid), "user_id": str(user_id)},
                            )
                    except Exception:
                        continue
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(user_id, websocket)
