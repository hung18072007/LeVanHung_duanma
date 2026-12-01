import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.admin_panel.models import ContentReport
from modules.messaging.schemas import (
    ConversationOut,
    CreateConversationRequest,
    MarkConversationReadRequest,
    MessageOut,
    ReportMessageRequest,
    SendMessageRequest,
    UpdateConversationRequest,
)
from modules.messaging.service import MessagingService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(tags=["Messaging"])


@router.post("/conversations", status_code=201, response_model=ApiResponse[ConversationOut])
async def create_conversation(
    payload: CreateConversationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ConversationOut]:
    res = await MessagingService(session).create_or_get_conversation(current_user.id, payload)
    return ApiResponse.ok(res)


@router.get("/conversations", response_model=ApiResponse[list[ConversationOut]])
async def list_conversations(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[ConversationOut]]:
    return ApiResponse.ok(await MessagingService(session).list_conversations(current_user.id))


@router.patch("/conversations/{conversation_id}", response_model=ApiResponse[ConversationOut])
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: UpdateConversationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ConversationOut]:
    res = await MessagingService(session).update_conversation(
        current_user.id, conversation_id, payload
    )
    return ApiResponse.ok(res)


@router.get(
    "/conversations/{conversation_id}/messages", response_model=ApiResponse[list[MessageOut]]
)
async def list_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MessageOut]]:
    return ApiResponse.ok(
        await MessagingService(session).list_messages(current_user.id, conversation_id, limit)
    )


@router.post(
    "/conversations/{conversation_id}/messages",
    status_code=201,
    response_model=ApiResponse[MessageOut],
)
async def send_message(
    conversation_id: uuid.UUID,
    payload: SendMessageRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MessageOut]:
    res = await MessagingService(session).send_message(
        sender_id=current_user.id,
        conversation_id=conversation_id,
        payload=payload,
    )
    return ApiResponse.ok(res)


@router.post("/conversations/{conversation_id}/read", response_model=ApiResponse[dict[str, bool]])
async def mark_conversation_read(
    conversation_id: uuid.UUID,
    payload: MarkConversationReadRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await MessagingService(session).mark_read(
        user_id=current_user.id,
        conversation_id=conversation_id,
        message_id=payload.message_id,
    )
    return ApiResponse.ok({"read": True})


@router.post(
    "/messages/{message_id}/report", status_code=201, response_model=ApiResponse[dict[str, str]]
)
async def report_message(
    message_id: uuid.UUID,
    payload: ReportMessageRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    report = ContentReport(
        reporter_id=current_user.id,
        source="USER_REPORT",
        target_type="MESSAGE",
        target_id=message_id,
        reason_code=payload.reason_code,
        description=payload.description,
        status="OPEN",
    )
    session.add(report)
    await session.commit()
    return ApiResponse.ok({"report_id": str(report.id), "status": report.status})
