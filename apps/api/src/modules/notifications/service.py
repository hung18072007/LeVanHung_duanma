import uuid
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.ws_manager import ws_manager
from modules.notifications.models import Notification
from modules.notifications.schemas import (
    NotificationActorOut,
    NotificationOut,
    NotificationsListOut,
)
from modules.users_auth.facade import UsersFacade


class NotificationService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)

    async def create_and_push(
        self,
        *,
        recipient_id: uuid.UUID,
        actor_id: uuid.UUID | None,
        notif_type: str,
        entity_type: str | None = None,
        entity_id: uuid.UUID | None = None,
        payload_json: dict[str, Any] | None = None,
    ) -> Notification | None:
        if actor_id is not None and actor_id == recipient_id:
            return None
        row = Notification(
            id=generate_uuid7(),
            recipient_id=recipient_id,
            actor_id=actor_id,
            notif_type=notif_type,
            entity_type=entity_type,
            entity_id=entity_id,
            payload_json=payload_json or {},
            is_read=False,
        )
        self._session.add(row)
        await self._session.commit()

        await ws_manager.send_to_user(
            recipient_id,
            "notification.new",
            {
                "id": str(row.id),
                "notif_type": row.notif_type,
                "entity_type": row.entity_type,
                "entity_id": str(row.entity_id) if row.entity_id else None,
                "payload_json": row.payload_json,
                "created_at": row.created_at.isoformat(),
            },
        )
        return row

    async def list_notifications(
        self, user_id: uuid.UUID, notif_type: str | None = None, limit: int = 40
    ) -> NotificationsListOut:
        stmt = select(Notification).where(Notification.recipient_id == user_id)
        if notif_type and notif_type != "ALL":
            stmt = stmt.where(Notification.notif_type == notif_type)
        rows = (
            (
                await self._session.execute(
                    stmt.order_by(Notification.created_at.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )

        unread_count = (
            await self._session.execute(
                select(func.count(Notification.id)).where(
                    Notification.recipient_id == user_id, Notification.is_read.is_(False)
                )
            )
        ).scalar_one()

        actor_ids = [r.actor_id for r in rows if r.actor_id is not None]
        authors = await self._users.get_author_summaries(actor_ids)

        items: list[NotificationOut] = []
        for r in rows:
            a = authors.get(r.actor_id) if r.actor_id else None
            items.append(
                NotificationOut(
                    id=r.id,
                    notif_type=r.notif_type,
                    entity_type=r.entity_type,
                    entity_id=r.entity_id,
                    payload_json=r.payload_json,
                    is_read=r.is_read,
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
        return NotificationsListOut(items=items, unread_count=int(unread_count))

    async def mark_read(
        self,
        *,
        user_id: uuid.UUID,
        notification_ids: list[uuid.UUID],
        mark_all: bool,
    ) -> int:
        if mark_all:
            await self._session.execute(
                update(Notification)
                .where(Notification.recipient_id == user_id, Notification.is_read.is_(False))
                .values(is_read=True)
            )
        elif notification_ids:
            await self._session.execute(
                update(Notification)
                .where(
                    Notification.recipient_id == user_id,
                    Notification.id.in_(notification_ids),
                )
                .values(is_read=True)
            )
        await self._session.commit()

        unread = (
            await self._session.execute(
                select(func.count(Notification.id)).where(
                    Notification.recipient_id == user_id, Notification.is_read.is_(False)
                )
            )
        ).scalar_one()
        return int(unread)
