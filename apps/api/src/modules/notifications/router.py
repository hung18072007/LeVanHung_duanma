import uuid

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.notifications.push_service import web_push_sender
from modules.notifications.schemas import (
    MarkNotificationsReadRequest,
    NotificationPreferenceOut,
    NotificationsListOut,
    PushSubscribeRequest,
    PushSubscriptionOut,
    PushUnsubscribeRequest,
    UpdateNotificationPreferenceRequest,
    VapidPublicKeyOut,
)
from modules.notifications.service import NotificationService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(tags=["Notifications"])


@router.get("/notifications", response_model=ApiResponse[NotificationsListOut])
async def list_notifications(
    notif_type: str | None = Query(default=None),
    category: str | None = Query(default=None),
    cursor: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[NotificationsListOut]:
    res = await NotificationService(session).list_notifications(
        current_user.id,
        notif_type=notif_type,
        category=category,
        cursor=cursor,
        limit=limit,
    )
    return ApiResponse.ok(res)


@router.get("/notifications/unread-count", response_model=ApiResponse[dict[str, int]])
async def get_unread_count(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    count = await NotificationService(session).get_unread_count(current_user.id)
    return ApiResponse.ok({"unread_count": count})


@router.post("/notifications/mark-read", response_model=ApiResponse[dict[str, int]])
async def mark_notifications_read(
    payload: MarkNotificationsReadRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    unread = await NotificationService(session).mark_read(
        user_id=current_user.id,
        notification_ids=payload.notification_ids,
        mark_all=payload.mark_all,
    )
    return ApiResponse.ok({"unread_count": unread})


@router.post("/notifications/read-all", response_model=ApiResponse[dict[str, int]])
async def mark_all_notifications_read(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    unread = await NotificationService(session).mark_read(
        user_id=current_user.id, notification_ids=[], mark_all=True
    )
    return ApiResponse.ok({"unread_count": unread})


@router.post("/notifications/{notification_id}/read", response_model=ApiResponse[dict[str, int]])
async def mark_single_notification_read(
    notification_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    unread = await NotificationService(session).mark_one_read(
        user_id=current_user.id, notification_id=notification_id
    )
    return ApiResponse.ok({"unread_count": unread})


@router.delete("/notifications/{notification_id}", response_model=ApiResponse[dict[str, object]])
async def delete_notification(
    notification_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    unread = await NotificationService(session).delete_notification(
        user_id=current_user.id, notification_id=notification_id
    )
    return ApiResponse.ok({"deleted": True, "unread_count": unread})


@router.get("/notification-preferences", response_model=ApiResponse[NotificationPreferenceOut])
async def get_notification_preferences(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[NotificationPreferenceOut]:
    return ApiResponse.ok(await NotificationService(session).get_preferences(current_user.id))


@router.patch("/notification-preferences", response_model=ApiResponse[NotificationPreferenceOut])
async def update_notification_preferences(
    payload: UpdateNotificationPreferenceRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[NotificationPreferenceOut]:
    return ApiResponse.ok(
        await NotificationService(session).update_preferences(current_user.id, payload)
    )


@router.get("/notifications/push/vapid-key", response_model=ApiResponse[VapidPublicKeyOut])
async def get_vapid_public_key(
    _: AuthenticatedUser = Depends(get_current_user),
) -> ApiResponse[VapidPublicKeyOut]:
    configured = web_push_sender.is_configured()
    pub = get_settings().vapid_public_key.strip() if configured else None
    return ApiResponse.ok(VapidPublicKeyOut(configured=configured, public_key=pub))


@router.get(
    "/notifications/push/subscriptions",
    response_model=ApiResponse[list[PushSubscriptionOut]],
)
async def list_push_subscriptions(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PushSubscriptionOut]]:
    return ApiResponse.ok(
        await NotificationService(session).list_push_subscriptions(current_user.id)
    )


@router.post(
    "/notifications/push/subscribe",
    status_code=201,
    response_model=ApiResponse[PushSubscriptionOut],
)
async def subscribe_push(
    payload: PushSubscribeRequest,
    user_agent: str | None = Header(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PushSubscriptionOut]:
    return ApiResponse.ok(
        await NotificationService(session).subscribe_push(
            user_id=current_user.id, payload=payload, user_agent=user_agent
        )
    )


@router.delete("/notifications/push/unsubscribe", response_model=ApiResponse[dict[str, bool]])
async def unsubscribe_push(
    payload: PushUnsubscribeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    removed = await NotificationService(session).unsubscribe_push(
        user_id=current_user.id, endpoint=payload.endpoint
    )
    return ApiResponse.ok({"unsubscribed": removed})
