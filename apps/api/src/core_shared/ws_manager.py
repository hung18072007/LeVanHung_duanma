import asyncio
import contextlib
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

from core_shared.redis_client import get_redis_client

logger = logging.getLogger(__name__)

MAX_CONNECTIONS_PER_USER = 5
PRESENCE_TTL_SECONDS = 60


class WebSocketManager:
    """Quản lý WebSocket connections, One-time WS Tickets, Presence & Redis Pub/Sub."""

    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, list[WebSocket]] = defaultdict(list)
        self._local_tickets: dict[str, tuple[uuid.UUID, float]] = {}
        self._local_presence: dict[uuid.UUID, float] = {}
        self._pubsub_task: asyncio.Task[None] | None = None

    async def issue_ws_ticket(self, user_id: uuid.UUID) -> tuple[str, int]:
        ticket = f"wst_{secrets.token_urlsafe(24)}"
        ttl = 30
        redis = get_redis_client()
        if redis is not None:
            try:
                await redis.setex(f"ws:ticket:{ticket}", ttl, str(user_id))
                return ticket, ttl
            except Exception:
                pass
        self._local_tickets[ticket] = (user_id, time.time() + ttl)
        return ticket, ttl

    async def consume_ws_ticket(self, ticket: str) -> uuid.UUID | None:
        if not ticket:
            return None
        redis = get_redis_client()
        if redis is not None:
            try:
                key = f"ws:ticket:{ticket}"
                uid_str = await redis.get(key)
                if uid_str:
                    await redis.delete(key)
                    return uuid.UUID(str(uid_str))
            except Exception:
                pass

        entry = self._local_tickets.pop(ticket, None)
        if entry is None:
            return None
        uid, exp = entry
        if time.time() > exp:
            return None
        return uid

    async def touch_presence(self, user_id: uuid.UUID) -> None:
        self._local_presence[user_id] = time.time() + PRESENCE_TTL_SECONDS
        redis = get_redis_client()
        if redis is not None:
            with contextlib.suppress(Exception):
                await redis.setex(f"presence:user:{user_id}", PRESENCE_TTL_SECONDS, "1")

    async def is_online(self, user_id: uuid.UUID) -> bool:
        redis = get_redis_client()
        if redis is not None:
            try:
                if await redis.exists(f"presence:user:{user_id}"):
                    return True
            except Exception:
                pass
        exp = self._local_presence.get(user_id, 0.0)
        return time.time() <= exp or len(self._connections.get(user_id, [])) > 0

    async def connect(self, user_id: uuid.UUID, websocket: WebSocket) -> bool:
        sockets = self._connections[user_id]
        if len(sockets) >= MAX_CONNECTIONS_PER_USER:
            oldest = sockets.pop(0)
            with contextlib.suppress(Exception):
                await oldest.close(code=4008, reason="Too many active connections")
        await websocket.accept()
        sockets.append(websocket)
        await self.touch_presence(user_id)
        return True

    def disconnect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        sockets = self._connections.get(user_id)
        if not sockets:
            return
        if websocket in sockets:
            sockets.remove(websocket)
        if not sockets:
            self._connections.pop(user_id, None)

    async def send_to_user(
        self, recipient_id: uuid.UUID, event_type: str, payload: dict[str, Any]
    ) -> None:
        envelope = {"type": event_type, "data": payload}
        raw = json.dumps(envelope, default=str, ensure_ascii=False)

        # Phát qua Redis Pub/Sub nếu có nhiều worker, đồng thời gửi trực tiếp cho socket nội bộ
        redis = get_redis_client()
        if redis is not None:
            try:
                await redis.publish(f"user:{recipient_id}", raw)
                # Nếu Pub/Sub listener đang chạy trong cùng process thì listener sẽ đẩy;
                # nhưng để chắc chắn ngay cả khi Redis mocked/không bật pubsub loop:
                if self._pubsub_task is not None and not self._pubsub_task.done():
                    return
            except Exception:
                pass

        await self._deliver_local(recipient_id, raw)

    async def _deliver_local(self, recipient_id: uuid.UUID, raw_json: str) -> None:
        sockets = list(self._connections.get(recipient_id, []))
        for ws in sockets:
            try:
                await ws.send_text(raw_json)
            except Exception:
                self.disconnect(recipient_id, ws)

    async def start_pubsub_listener(self) -> None:
        redis = get_redis_client()
        if redis is None or self._pubsub_task is not None:
            return
        try:
            if not await redis.ping():
                return
        except Exception:
            return

        async def _loop() -> None:
            try:
                pubsub = redis.pubsub()
                await pubsub.psubscribe("user:*")
                async for msg in pubsub.listen():
                    if msg.get("type") != "pmessage":
                        continue
                    channel = str(msg.get("channel", ""))
                    if not channel.startswith("user:"):
                        continue
                    try:
                        uid = uuid.UUID(channel.split(":", 1)[1])
                        await self._deliver_local(uid, str(msg.get("data", "")))
                    except Exception:
                        continue
            except asyncio.CancelledError:
                return
            except Exception as exc:
                logger.warning("Redis Pub/Sub listener stopped: %s", exc)

        self._pubsub_task = asyncio.create_task(_loop())

    async def stop_pubsub_listener(self) -> None:
        if self._pubsub_task is not None:
            self._pubsub_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._pubsub_task
            self._pubsub_task = None


ws_manager = WebSocketManager()
