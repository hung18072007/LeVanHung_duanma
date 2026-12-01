import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class NotificationActorOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None


class NotificationOut(BaseModel):
    id: uuid.UUID
    notif_type: str
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    payload_json: dict[str, Any] = Field(default_factory=dict)
    is_read: bool
    created_at: datetime
    actor: NotificationActorOut | None = None


class NotificationsListOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int


class MarkNotificationsReadRequest(BaseModel):
    notification_ids: list[uuid.UUID] = Field(default_factory=list)
    mark_all: bool = False
