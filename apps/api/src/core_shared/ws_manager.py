import asyncio
import contextlib
import json
import logging
import secrets
import time
import uuid
from collections import defaultdict, deque
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from fastapi import WebSocket

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.redis_client import get_redis_client

logger = logging.getLogger(__name__)

PRESENCE_TTL_SECONDS = 60
_RECENT_EVENT_CACHE_MAX = 2048


class WebSocketManager:
    """Quản lý WebSocket connections, One-time WS Tickets, Presence, Dedup & Redis Pub/Sub."""

    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, list[WebSocket]] = defaultdict(list)
        self._local_tickets: dict[str, tuple[uuid.UUID, float]] = {}
        self._local_presence: dict[uuid.UUID, float] = {}
        self._pubsub_task: asyncio.Task[None] | None = None
        self._recent_events: deque[tuple[uuid.UUID, str]] = deque(maxlen=_RECENT_EVENT_CACHE_MAX)
        self._recent_events_set: set[tuple[uuid.UUID, str]] = set()

    @staticmethod
    def build_event_envelope(
        event_type: str,
        payload: dict[str, Any],
        *,
        conversation_id: uuid.UUID | str | None = None,
        sender_id: uuid.UUID | str | None = None,
        event_id: str | None = None,
    ) -> dict[str, Any]:
        eid = event_id or str(generate_uuid7())
        now_iso = datetime.now(UTC).isoformat()
        conv_str = str(conversation_id) if conversation_id is not None else None
        sender_str = str(sender_id) if sender_id is not None else None
        return {
            "event_id": eid,
            "event_type": event_type,
            "conversation_id": conv_str,
            "sender_id": sender_str,
            "payload": payload,
            "created_at": now_iso,
            # Alias tương thích ngược cho consumer cũ
            "type": event_type,
            "data": payload,
        }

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

    async def clear_presence(self, user_id: uuid.UUID) -> None:
        self._local_presence.pop(user_id, None)
        redis = get_redis_client()
        if redis is not None:
            with contextlib.suppress(Exception):
                await redis.delete(f"presence:user:{user_id}")

    async def is_online(self, user_id: uuid.UUID) -> bool:
        if len(self._connections.get(user_id, [])) > 0:
            return True
        redis = get_redis_client()
        if redis is not None:
            try:
                if await redis.exists(f"presence:user:{user_id}"):
                    return True
            except Exception:
                pass
        exp = self._local_presence.get(user_id, 0.0)
        return time.time() <= exp

    def active_connection_count(self, user_id: uuid.UUID) -> int:
        return len(self._connections.get(user_id, []))

    async def connect(
        self, user_id: uuid.UUID, websocket: WebSocket, *, already_accepted: bool = False
    ) -> bool:
        max_conns = max(1, get_settings().ws_max_connections_per_user)
        sockets = self._connections[user_id]
        was_offline = len(sockets) == 0
        while len(sockets) >= max_conns:
            oldest = sockets.pop(0)
            with contextlib.suppress(Exception):
                await oldest.close(code=4008, reason="Too many active connections")
        if not already_accepted:
            await websocket.accept()
        sockets.append(websocket)
        await self.touch_presence(user_id)
        return was_offline

    def disconnect(self, user_id: uuid.UUID, websocket: WebSocket) -> bool:
        sockets = self._connections.get(user_id)
        if not sockets:
            return True
        if websocket in sockets:
            sockets.remove(websocket)
        if not sockets:
            self._connections.pop(user_id, None)
            self._local_presence.pop(user_id, None)
            return True
        return False

    def _mark_event_seen(self, recipient_id: uuid.UUID, event_id: str | None) -> bool:
        """Trả False nếu event_id đã giao cho user trên worker này (chống duplicate)."""
        if not event_id:
            return True
        key = (recipient_id, event_id)
        if key in self._recent_events_set:
            return False
        if len(self._recent_events) >= _RECENT_EVENT_CACHE_MAX:
            evicted = self._recent_events.popleft()
            self._recent_events_set.discard(evicted)
        self._recent_events.append(key)
        self._recent_events_set.add(key)
        return True

    async def send_to_user(
        self,
        recipient_id: uuid.UUID,
        event_type: str,
        payload: dict[str, Any],
        *,
        conversation_id: uuid.UUID | str | None = None,
        sender_id: uuid.UUID | str | None = None,
        event_id: str | None = None,
    ) -> str:
        envelope = self.build_event_envelope(
            event_type,
            payload,
            conversation_id=conversation_id,
            sender_id=sender_id,
            event_id=event_id,
        )
        resolved_event_id = str(envelope["event_id"])
        raw = json.dumps(envelope, default=str, ensure_ascii=False)

        redis = get_redis_client()
        if redis is not None:
            try:
                await redis.publish(f"user:{recipient_id}", raw)
                if self._pubsub_task is not None and not self._pubsub_task.done():
                    return resolved_event_id
            except Exception:
                pass

        await self._deliver_local(recipient_id, raw, event_id=resolved_event_id)
        return resolved_event_id

    async def send_to_users(
        self,
        recipient_ids: Iterable[uuid.UUID],
        event_type: str,
        payload: dict[str, Any],
        *,
        conversation_id: uuid.UUID | str | None = None,
        sender_id: uuid.UUID | str | None = None,
        exclude_user_id: uuid.UUID | None = None,
    ) -> None:
        unique_ids = {uid for uid in recipient_ids if uid != exclude_user_id}
        shared_event_id = str(generate_uuid7())
        for uid in unique_ids:
            await self.send_to_user(
                uid,
                event_type,
                payload,
                conversation_id=conversation_id,
                sender_id=sender_id,
                event_id=shared_event_id,
            )

    async def _deliver_local(
        self, recipient_id: uuid.UUID, raw_json: str, *, event_id: str | None = None
    ) -> None:
        if not self._mark_event_seen(recipient_id, event_id):
            return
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
                        raw_str = str(msg.get("data", ""))
                        parsed = json.loads(raw_str)
                        eid = parsed.get("event_id") if isinstance(parsed, dict) else None
                        await self._deliver_local(uid, raw_str, event_id=eid)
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
