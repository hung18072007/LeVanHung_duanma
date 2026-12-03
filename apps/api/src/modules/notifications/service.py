import hashlib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.exceptions import NotFoundError, ValidationAppError
from core_shared.ws_manager import ws_manager
from modules.notifications.models import (
    DeviceSubscription,
    Notification,
    NotificationDelivery,
    NotificationPreference,
)
from modules.notifications.push_service import web_push_sender
from modules.notifications.schemas import (
    NotificationActorOut,
    NotificationOut,
    NotificationPreferenceOut,
    NotificationsListOut,
    PushSubscribeRequest,
    PushSubscriptionOut,
    UpdateNotificationPreferenceRequest,
)
from modules.users_auth.facade import UsersFacade

DEFAULT_NOTIFICATION_TYPES: dict[str, bool] = {
    "NEW_MESSAGE": True,
    "COMMENT_MENTION": True,
    "FOLLOW": True,
    "POST_LIKE": True,
    "COMMENT": True,
    "REPLY": True,
    "POST_SHARE": True,
    "GROUP_INVITE": True,
    "ACCOUNT_SECURITY": True,
    "SYSTEM": True,
    "AI_AGENT": True,
    "AI_AGENT_APPROVAL": True,
    "AI_AGENT_RESULT": True,
    "REPORT_RECEIVED": True,
    "REPORT_STATUS_CHANGED": True,
    "CONTENT_REMOVED": True,
    "ACCOUNT_RESTRICTED": True,
    "ACCOUNT_SUSPENDED": True,
    "APPEAL_RECEIVED": True,
    "APPEAL_DECISION": True,
    "RESTRICTION_EXPIRED": True,
}

_CATEGORY_BY_TYPE: dict[str, str] = {
    "NEW_MESSAGE": "MESSAGE",
    "GROUP_INVITE": "GROUP",
    "ACCOUNT_SECURITY": "ACCOUNT",
    "SYSTEM": "SYSTEM",
    "AI_AGENT_APPROVAL": "AI_AGENT",
    "AI_AGENT_RESULT": "AI_AGENT",
    "AI_AGENT": "AI_AGENT",
    "REPORT_RECEIVED": "SYSTEM",
    "REPORT_STATUS_CHANGED": "SYSTEM",
    "CONTENT_REMOVED": "ACCOUNT",
    "ACCOUNT_RESTRICTED": "ACCOUNT",
    "ACCOUNT_SUSPENDED": "ACCOUNT",
    "APPEAL_RECEIVED": "ACCOUNT",
    "APPEAL_DECISION": "ACCOUNT",
    "RESTRICTION_EXPIRED": "ACCOUNT",
}


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def _endpoint_hash(endpoint: str) -> str:
    return hashlib.sha256(endpoint.strip().encode("utf-8")).hexdigest()


def _safe_push_text(
    notif_type: str, actor_name: str | None, payload_json: dict[str, Any]
) -> tuple[str, str]:
    """Tạo nội dung push an toàn — KHÔNG lộ nội dung nhạy cảm của tin nhắn mặc định."""
    if notif_type == "NEW_MESSAGE":
        sender = actor_name or str(payload_json.get("sender_name") or "ai đó")
        return ("VYRO Tin nhắn mới", f"Bạn có tin nhắn mới từ {sender}.")
    if notif_type == "AI_AGENT_APPROVAL":
        return (
            "VYRO AI Agent cần phê duyệt",
            str(payload_json.get("text") or "Có tác vụ đang chờ duyệt."),
        )
    if notif_type == "AI_AGENT_RESULT":
        return ("VYRO AI Agent", str(payload_json.get("text") or "Tác vụ AI Agent đã cập nhật."))
    prefix = f"@{actor_name} " if actor_name else ""
    body = str(payload_json.get("text") or f"Bạn có thông báo mới ({notif_type}).")
    return ("VYRO Social", f"{prefix}{body}".strip())


def _target_url(entity_type: str | None, entity_id: uuid.UUID | None, notif_type: str) -> str:
    if notif_type == "NEW_MESSAGE" or entity_type == "conversation":
        return f"/messages?conversationId={entity_id}" if entity_id else "/messages"
    if entity_type == "post" and entity_id:
        return f"/post/{entity_id}"
    if entity_type == "ai_task" or notif_type.startswith("AI_AGENT"):
        return f"/ai/agents?taskId={entity_id}" if entity_id else "/ai/agents"
    if notif_type == "ACCOUNT_SECURITY":
        return "/settings/security"
    if notif_type in (
        "CONTENT_REMOVED",
        "ACCOUNT_RESTRICTED",
        "ACCOUNT_SUSPENDED",
        "APPEAL_RECEIVED",
        "APPEAL_DECISION",
        "RESTRICTION_EXPIRED",
    ):
        return "/safety/account-status"
    return "/notifications"


class NotificationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)

    async def _get_or_init_pref(self, user_id: uuid.UUID) -> NotificationPreference:
        pref = (
            await self._session.execute(
                select(NotificationPreference).where(NotificationPreference.user_id == user_id)
            )
        ).scalar_one_or_none()
        if pref is None:
            pref = NotificationPreference(
                user_id=user_id,
                in_app_enabled=True,
                web_push_enabled=True,
                type_settings_json=dict(DEFAULT_NOTIFICATION_TYPES),
            )
            self._session.add(pref)
            await self._session.flush()
        return pref

    async def create_and_push(
        self,
        *,
        recipient_id: uuid.UUID,
        actor_id: uuid.UUID | None,
        notif_type: str,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        payload_json: dict[str, Any] | None = None,
        category: str | None = None,
        dedup_key: str | None = None,
        dedup_window_seconds: int = 120,
    ) -> Notification | None:
        if actor_id is not None and actor_id == recipient_id:
            return None
        if actor_id is not None:
            if await self._users.is_notification_muted(recipient_id, actor_id):
                return None
            if await self._users.is_restricted_for(recipient_id, actor_id, "interactions"):
                return None

        pref = await self._get_or_init_pref(recipient_id)
        now = datetime.now(UTC)

        # Kiểm tra tắt tiếng hoặc tắt loại thông báo
        if not pref.in_app_enabled:
            return None
        muted_until = _as_utc(pref.mute_all_until)
        if muted_until is not None and muted_until > now:
            return None
        type_settings = {**DEFAULT_NOTIFICATION_TYPES, **(pref.type_settings_json or {})}
        if not type_settings.get(notif_type, True):
            return None

        # Chống thông báo trùng lặp theo dedup_key trong cửa sổ thời gian
        if dedup_key:
            cutoff = now - timedelta(seconds=dedup_window_seconds)
            existing = (
                await self._session.execute(
                    select(Notification)
                    .where(
                        Notification.recipient_id == recipient_id,
                        Notification.dedup_key == dedup_key,
                        Notification.created_at >= cutoff,
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if existing is not None:
                return existing

        resolved_category = category or _CATEGORY_BY_TYPE.get(notif_type, "SOCIAL")
        row = Notification(
            id=generate_uuid7(),
            recipient_id=recipient_id,
            actor_id=actor_id,
            notif_type=notif_type,
            category=resolved_category,
            entity_type=entity_type,
            entity_id=entity_id,
            dedup_key=dedup_key,
            payload_json=payload_json or {},
            is_read=False,
            created_at=now,
        )
        self._session.add(row)
        await self._session.flush()

        # Ghi nhận delivery IN_APP
        self._session.add(
            NotificationDelivery(
                id=generate_uuid7(),
                notification_id=row.id,
                channel="IN_APP",
                status="SENT",
                attempts=1,
                delivered_at=now,
                created_at=now,
            )
        )
        await self._session.commit()

        actor_summary = (
            (await self._users.get_author_summaries([actor_id])).get(actor_id) if actor_id else None
        )
        actor_out = (
            {
                "id": str(actor_summary.id),
                "username": actor_summary.username,
                "display_name": actor_summary.display_name,
                "avatar_url": actor_summary.avatar_url,
            }
            if actor_summary
            else None
        )
        ws_payload = {
            "id": str(row.id),
            "notif_type": row.notif_type,
            "category": row.category,
            "entity_type": row.entity_type,
            "entity_id": str(row.entity_id) if row.entity_id else None,
            "payload_json": row.payload_json,
            "is_read": row.is_read,
            "created_at": row.created_at.isoformat(),
            "actor": actor_out,
        }
        await ws_manager.send_to_user(
            recipient_id,
            "notification:new",
            ws_payload,
            sender_id=actor_id,
        )

        # Web Push delivery (chỉ gửi thật khi bật web_push_enabled và có subscription active)
        if pref.web_push_enabled:
            subs = (
                (
                    await self._session.execute(
                        select(DeviceSubscription).where(
                            DeviceSubscription.user_id == recipient_id,
                            DeviceSubscription.is_active.is_(True),
                        )
                    )
                )
                .scalars()
                .all()
            )
            if subs:
                title, body = _safe_push_text(
                    row.notif_type,
                    actor_summary.username if actor_summary else None,
                    row.payload_json,
                )
                push_data = {
                    "title": title,
                    "body": body,
                    "url": _target_url(row.entity_type, row.entity_id, row.notif_type),
                    "notification_id": str(row.id),
                    "notif_type": row.notif_type,
                }
                for sub in subs:
                    outcome = await web_push_sender.send(
                        endpoint=sub.endpoint,
                        p256dh_key=sub.p256dh_key,
                        auth_key=sub.auth_key,
                        payload=push_data,
                    )
                    if outcome.status == "REVOKED":
                        sub.is_active = False
                        sub.revoked_at = datetime.now(UTC)
                    elif outcome.status == "SENT":
                        sub.last_used_at = datetime.now(UTC)
                    self._session.add(
                        NotificationDelivery(
                            id=generate_uuid7(),
                            notification_id=row.id,
                            subscription_id=sub.id,
                            channel="WEB_PUSH",
                            status=outcome.status,
                            attempts=1,
                            http_status=outcome.http_status,
                            error_message=outcome.error_message,
                            delivered_at=datetime.now(UTC) if outcome.status == "SENT" else None,
                            created_at=datetime.now(UTC),
                        )
                    )
                await self._session.commit()

        return row

    async def get_unread_count(self, user_id: uuid.UUID) -> int:
        unread = (
            await self._session.execute(
                select(func.count(Notification.id)).where(
                    Notification.recipient_id == user_id, Notification.is_read.is_(False)
                )
            )
        ).scalar_one()
        return int(unread)

    async def list_notifications(
        self,
        user_id: uuid.UUID,
        *,
        notif_type: str | None = None,
        category: str | None = None,
        cursor: uuid.UUID | None = None,
        limit: int = 40,
    ) -> NotificationsListOut:
        stmt = select(Notification).where(Notification.recipient_id == user_id)
        if notif_type and notif_type != "ALL":
            stmt = stmt.where(Notification.notif_type == notif_type)
        if category and category != "ALL":
            stmt = stmt.where(Notification.category == category)
        if cursor is not None:
            anchor = (
                await self._session.execute(
                    select(Notification).where(
                        Notification.id == cursor, Notification.recipient_id == user_id
                    )
                )
            ).scalar_one_or_none()
            if anchor is not None:
                stmt = stmt.where(
                    or_(
                        Notification.created_at < anchor.created_at,
                        (Notification.created_at == anchor.created_at)
                        & (Notification.id < anchor.id),
                    )
                )

        rows = list(
            (
                await self._session.execute(
                    stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(
                        limit + 1
                    )
                )
            )
            .scalars()
            .all()
        )
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = page_rows[-1].id if (has_more and page_rows) else None

        unread_count = await self.get_unread_count(user_id)
        actor_ids = [r.actor_id for r in page_rows if r.actor_id is not None]
        authors = await self._users.get_author_summaries(actor_ids)

        items: list[NotificationOut] = []
        for r in page_rows:
            a = authors.get(r.actor_id) if r.actor_id else None
            items.append(
                NotificationOut(
                    id=r.id,
                    notif_type=r.notif_type,
                    category=r.category,
                    entity_type=r.entity_type,
                    entity_id=r.entity_id,
                    payload_json=r.payload_json,
                    is_read=r.is_read,
                    read_at=r.read_at,
                    created_at=r.created_at,
                    actor=NotificationActorOut(
                        id=a.id,
                        username=a.username,
                        display_name=a.display_name,
                        avatar_url=a.avatar_url,
                    )
                    if a
                    else None,
                )
            )
        return NotificationsListOut(
            items=items,
            unread_count=unread_count,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def mark_read(
        self,
        *,
        user_id: uuid.UUID,
        notification_ids: list[uuid.UUID],
        mark_all: bool,
    ) -> int:
        now = datetime.now(UTC)
        if mark_all:
            await self._session.execute(
                update(Notification)
                .where(Notification.recipient_id == user_id, Notification.is_read.is_(False))
                .values(is_read=True, read_at=now)
            )
        elif notification_ids:
            await self._session.execute(
                update(Notification)
                .where(
                    Notification.recipient_id == user_id,
                    Notification.id.in_(notification_ids),
                )
                .values(is_read=True, read_at=now)
            )
        await self._session.commit()

        unread = await self.get_unread_count(user_id)
        await ws_manager.send_to_user(
            user_id,
            "notification:sync",
            {
                "unread_count": unread,
                "mark_all": mark_all,
                "notification_ids": [str(nid) for nid in notification_ids],
            },
            sender_id=user_id,
        )
        return unread

    async def mark_one_read(self, *, user_id: uuid.UUID, notification_id: uuid.UUID) -> int:
        row = (
            await self._session.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.recipient_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="NOTIFICATION_NOT_FOUND", message="Không tìm thấy thông báo.")
        return await self.mark_read(
            user_id=user_id, notification_ids=[notification_id], mark_all=False
        )

    async def delete_notification(self, *, user_id: uuid.UUID, notification_id: uuid.UUID) -> int:
        row = (
            await self._session.execute(
                select(Notification).where(
                    Notification.id == notification_id,
                    Notification.recipient_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="NOTIFICATION_NOT_FOUND", message="Không tìm thấy thông báo.")
        await self._session.execute(
            delete(Notification).where(
                Notification.id == notification_id, Notification.recipient_id == user_id
            )
        )
        await self._session.commit()
        unread = await self.get_unread_count(user_id)
        await ws_manager.send_to_user(
            user_id,
            "notification:sync",
            {"unread_count": unread, "deleted_id": str(notification_id)},
            sender_id=user_id,
        )
        return unread

    async def get_preferences(self, user_id: uuid.UUID) -> NotificationPreferenceOut:
        pref = await self._get_or_init_pref(user_id)
        await self._session.commit()
        return NotificationPreferenceOut(
            in_app_enabled=pref.in_app_enabled,
            web_push_enabled=pref.web_push_enabled,
            mute_all_until=pref.mute_all_until,
            type_settings={**DEFAULT_NOTIFICATION_TYPES, **(pref.type_settings_json or {})},
        )

    async def update_preferences(
        self, user_id: uuid.UUID, payload: UpdateNotificationPreferenceRequest
    ) -> NotificationPreferenceOut:
        pref = await self._get_or_init_pref(user_id)
        now = datetime.now(UTC)
        if payload.in_app_enabled is not None:
            pref.in_app_enabled = payload.in_app_enabled
        if payload.web_push_enabled is not None:
            pref.web_push_enabled = payload.web_push_enabled
        if payload.mute_minutes is not None:
            pref.mute_all_until = (
                now + timedelta(minutes=payload.mute_minutes) if payload.mute_minutes > 0 else None
            )
        if payload.type_settings is not None:
            merged = {**DEFAULT_NOTIFICATION_TYPES, **(pref.type_settings_json or {})}
            for k, v in payload.type_settings.items():
                if k in DEFAULT_NOTIFICATION_TYPES:
                    merged[k] = bool(v)
            pref.type_settings_json = merged
        pref.updated_at = now
        await self._session.commit()
        return NotificationPreferenceOut(
            in_app_enabled=pref.in_app_enabled,
            web_push_enabled=pref.web_push_enabled,
            mute_all_until=pref.mute_all_until,
            type_settings={**DEFAULT_NOTIFICATION_TYPES, **(pref.type_settings_json or {})},
        )

    async def subscribe_push(
        self,
        *,
        user_id: uuid.UUID,
        payload: PushSubscribeRequest,
        user_agent: str | None = None,
    ) -> PushSubscriptionOut:
        parsed = urlparse(payload.endpoint.strip())
        if parsed.scheme not in ("https", "http") or not parsed.netloc:
            raise ValidationAppError(
                code="INVALID_PUSH_ENDPOINT", message="Push subscription endpoint không hợp lệ."
            )
        if parsed.scheme == "http" and get_settings().app_env == "production":
            raise ValidationAppError(
                code="HTTPS_REQUIRED", message="Push endpoint phải dùng HTTPS trên production."
            )

        ep_hash = _endpoint_hash(payload.endpoint)
        existing = (
            await self._session.execute(
                select(DeviceSubscription).where(
                    DeviceSubscription.user_id == user_id,
                    DeviceSubscription.endpoint_hash == ep_hash,
                )
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if existing is None:
            existing = DeviceSubscription(
                id=generate_uuid7(),
                user_id=user_id,
                endpoint=payload.endpoint.strip(),
                endpoint_hash=ep_hash,
                p256dh_key=payload.keys.p256dh,
                auth_key=payload.keys.auth,
                device_label=payload.device_label,
                user_agent=(user_agent or "")[:255] or None,
                is_active=True,
                created_at=now,
            )
            self._session.add(existing)
        else:
            existing.endpoint = payload.endpoint.strip()
            existing.p256dh_key = payload.keys.p256dh
            existing.auth_key = payload.keys.auth
            if payload.device_label is not None:
                existing.device_label = payload.device_label
            if user_agent:
                existing.user_agent = user_agent[:255]
            existing.is_active = True
            existing.revoked_at = None

        await self._session.commit()
        return PushSubscriptionOut(
            id=existing.id,
            endpoint=existing.endpoint,
            device_label=existing.device_label,
            is_active=existing.is_active,
            last_used_at=existing.last_used_at,
            created_at=existing.created_at,
        )

    async def unsubscribe_push(self, *, user_id: uuid.UUID, endpoint: str) -> bool:
        ep_hash = _endpoint_hash(endpoint)
        sub = (
            await self._session.execute(
                select(DeviceSubscription).where(
                    DeviceSubscription.user_id == user_id,
                    DeviceSubscription.endpoint_hash == ep_hash,
                )
            )
        ).scalar_one_or_none()
        if sub is None:
            return False
        sub.is_active = False
        sub.revoked_at = datetime.now(UTC)
        await self._session.commit()
        return True

    async def list_push_subscriptions(self, user_id: uuid.UUID) -> list[PushSubscriptionOut]:
        rows = (
            (
                await self._session.execute(
                    select(DeviceSubscription)
                    .where(
                        DeviceSubscription.user_id == user_id,
                        DeviceSubscription.is_active.is_(True),
                    )
                    .order_by(DeviceSubscription.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [
            PushSubscriptionOut(
                id=r.id,
                endpoint=r.endpoint,
                device_label=r.device_label,
                is_active=r.is_active,
                last_used_at=r.last_used_at,
                created_at=r.created_at,
            )
            for r in rows
        ]
