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
    category: str = "SOCIAL"
    entity_type: str | None = None
    entity_id: uuid.UUID | None = None
    payload_json: dict[str, Any] = Field(default_factory=dict)
    is_read: bool
    read_at: datetime | None = None
    created_at: datetime
    actor: NotificationActorOut | None = None


class NotificationsListOut(BaseModel):
    items: list[NotificationOut]
    unread_count: int
    next_cursor: uuid.UUID | None = None
    has_more: bool = False


class MarkNotificationsReadRequest(BaseModel):
    notification_ids: list[uuid.UUID] = Field(default_factory=list)
    mark_all: bool = False


class NotificationPreferenceOut(BaseModel):
    in_app_enabled: bool = True
    web_push_enabled: bool = True
    mute_all_until: datetime | None = None
    type_settings: dict[str, bool] = Field(default_factory=dict)


class UpdateNotificationPreferenceRequest(BaseModel):
    in_app_enabled: bool | None = None
    web_push_enabled: bool | None = None
    mute_minutes: int | None = Field(default=None, ge=0, le=525600)
    type_settings: dict[str, bool] | None = None


class PushSubscriptionKeysIn(BaseModel):
    p256dh: str = Field(min_length=16, max_length=512)
    auth: str = Field(min_length=8, max_length=256)


class PushSubscribeRequest(BaseModel):
    endpoint: str = Field(min_length=12, max_length=2000)
    keys: PushSubscriptionKeysIn
    device_label: str | None = Field(default=None, max_length=120)


class PushUnsubscribeRequest(BaseModel):
    endpoint: str = Field(min_length=12, max_length=2000)


class PushSubscriptionOut(BaseModel):
    id: uuid.UUID
    endpoint: str
    device_label: str | None = None
    is_active: bool
    last_used_at: datetime | None = None
    created_at: datetime


class VapidPublicKeyOut(BaseModel):
    configured: bool
    public_key: str | None = None
