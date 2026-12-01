from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.notifications.schemas import MarkNotificationsReadRequest, NotificationsListOut
from modules.notifications.service import NotificationService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=ApiResponse[NotificationsListOut])
async def list_notifications(
    notif_type: str | None = Query(default=None),
    limit: int = Query(default=40, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[NotificationsListOut]:
    res = await NotificationService(session).list_notifications(
        current_user.id, notif_type=notif_type, limit=limit
    )
    return ApiResponse.ok(res)


@router.post("/mark-read", response_model=ApiResponse[dict[str, int]])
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
