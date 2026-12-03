import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.messaging.schemas import (
    AddConversationMembersRequest,
    ConversationOut,
    CreateConversationRequest,
    EditMessageRequest,
    MarkConversationReadRequest,
    MarkDeliveredRequest,
    MarkMessageReadRequest,
    MessageAttachmentOut,
    MessageOut,
    MessagePinOut,
    MessageReactionRequest,
    MessageReceiptOut,
    ReportMessageRequest,
    SendMessageRequest,
    UpdateConversationRequest,
)
from modules.messaging.service import MessagingService
from modules.trust_safety.schemas import CreateReportRequest
from modules.trust_safety.service import TrustSafetyService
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
    q: str | None = Query(default=None, max_length=100),
    archived: bool | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[ConversationOut]]:
    return ApiResponse.ok(
        await MessagingService(session).list_conversations(
            current_user.id, q=q, archived=archived, limit=limit
        )
    )


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[ConversationOut])
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ConversationOut]:
    return ApiResponse.ok(
        await MessagingService(session).get_conversation(current_user.id, conversation_id)
    )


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


@router.post(
    "/conversations/{conversation_id}/members", response_model=ApiResponse[ConversationOut]
)
async def add_conversation_members(
    conversation_id: uuid.UUID,
    payload: AddConversationMembersRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ConversationOut]:
    res = await MessagingService(session).add_members(
        current_user.id, conversation_id, payload.user_ids
    )
    return ApiResponse.ok(res)


@router.delete(
    "/conversations/{conversation_id}/members/{user_id}",
    response_model=ApiResponse[ConversationOut],
)
async def remove_conversation_member(
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ConversationOut]:
    res = await MessagingService(session).remove_member(current_user.id, conversation_id, user_id)
    return ApiResponse.ok(res)


@router.get(
    "/conversations/{conversation_id}/messages", response_model=ApiResponse[list[MessageOut]]
)
async def list_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    before_id: uuid.UUID | None = Query(default=None),
    after_id: uuid.UUID | None = Query(default=None),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MessageOut]]:
    return ApiResponse.ok(
        await MessagingService(session).list_messages(
            current_user.id,
            conversation_id,
            limit=limit,
            before_id=before_id,
            after_id=after_id,
        )
    )


@router.get(
    "/conversations/{conversation_id}/messages/search",
    response_model=ApiResponse[list[MessageOut]],
)
async def search_messages(
    conversation_id: uuid.UUID,
    q: str = Query(min_length=1, max_length=120),
    limit: int = Query(default=30, ge=1, le=60),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MessageOut]]:
    return ApiResponse.ok(
        await MessagingService(session).search_messages(
            current_user.id, conversation_id, q=q, limit=limit
        )
    )


@router.get(
    "/conversations/{conversation_id}/pins",
    response_model=ApiResponse[list[MessagePinOut]],
)
async def list_pinned_messages(
    conversation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MessagePinOut]]:
    return ApiResponse.ok(
        await MessagingService(session).list_pinned_messages(current_user.id, conversation_id)
    )


@router.get(
    "/conversations/{conversation_id}/attachments",
    response_model=ApiResponse[list[MessageAttachmentOut]],
)
async def list_shared_attachments(
    conversation_id: uuid.UUID,
    limit: int = Query(default=50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MessageAttachmentOut]]:
    return ApiResponse.ok(
        await MessagingService(session).list_shared_attachments(
            current_user.id, conversation_id, limit=limit
        )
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


@router.patch("/messages/{message_id}", response_model=ApiResponse[MessageOut])
async def edit_message(
    message_id: uuid.UUID,
    payload: EditMessageRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MessageOut]:
    res = await MessagingService(session).edit_message(
        user_id=current_user.id, message_id=message_id, new_body=payload.body
    )
    return ApiResponse.ok(res)


@router.delete("/messages/{message_id}", response_model=ApiResponse[dict[str, object]])
async def delete_message(
    message_id: uuid.UUID,
    scope: Literal["unsend", "for_me"] = Query(default="unsend"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    res = await MessagingService(session).delete_or_unsend_message(
        user_id=current_user.id, message_id=message_id, scope=scope
    )
    return ApiResponse.ok(res)


@router.post("/messages/{message_id}/reactions", response_model=ApiResponse[MessageOut])
async def add_reaction(
    message_id: uuid.UUID,
    payload: MessageReactionRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MessageOut]:
    return ApiResponse.ok(
        await MessagingService(session).add_reaction(
            user_id=current_user.id, message_id=message_id, emoji=payload.emoji
        )
    )


@router.delete("/messages/{message_id}/reactions", response_model=ApiResponse[MessageOut])
async def remove_reaction(
    message_id: uuid.UUID,
    emoji: str | None = Query(default=None, max_length=32),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MessageOut]:
    return ApiResponse.ok(
        await MessagingService(session).remove_reaction(
            user_id=current_user.id, message_id=message_id, emoji=emoji
        )
    )


@router.post("/messages/{message_id}/pin", response_model=ApiResponse[MessageOut])
async def pin_message(
    message_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MessageOut]:
    return ApiResponse.ok(
        await MessagingService(session).pin_message(
            user_id=current_user.id, message_id=message_id, pin=True
        )
    )


@router.delete("/messages/{message_id}/pin", response_model=ApiResponse[MessageOut])
async def unpin_message(
    message_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[MessageOut]:
    return ApiResponse.ok(
        await MessagingService(session).pin_message(
            user_id=current_user.id, message_id=message_id, pin=False
        )
    )


@router.post(
    "/conversations/{conversation_id}/delivered", response_model=ApiResponse[dict[str, int]]
)
async def mark_conversation_delivered(
    conversation_id: uuid.UUID,
    payload: MarkDeliveredRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    count = await MessagingService(session).mark_delivered(
        user_id=current_user.id,
        conversation_id=conversation_id,
        message_ids=payload.message_ids,
        device_id=payload.device_id,
    )
    return ApiResponse.ok({"delivered_count": count})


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
        device_id=payload.device_id,
    )
    return ApiResponse.ok({"read": True})


@router.post("/messages/{message_id}/read", response_model=ApiResponse[dict[str, bool]])
async def mark_message_read(
    message_id: uuid.UUID,
    payload: MarkMessageReadRequest | None = None,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    svc = MessagingService(session)
    msg = await svc._get_message_or_404(message_id)
    await svc.mark_read(
        user_id=current_user.id,
        conversation_id=msg.conversation_id,
        message_id=msg.id,
        device_id=payload.device_id if payload else None,
    )
    return ApiResponse.ok({"read": True})


@router.get("/messages/{message_id}/receipts", response_model=ApiResponse[list[MessageReceiptOut]])
async def get_message_receipts(
    message_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[MessageReceiptOut]]:
    return ApiResponse.ok(
        await MessagingService(session).get_message_receipts(
            user_id=current_user.id, message_id=message_id
        )
    )


@router.post(
    "/messages/{message_id}/report", status_code=201, response_model=ApiResponse[dict[str, str]]
)
async def report_message(
    message_id: uuid.UUID,
    payload: ReportMessageRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    svc = MessagingService(session)
    msg = await svc._get_message_or_404(message_id)
    await svc._require_active_member(msg.conversation_id, current_user.id)
    cat = "SEXUAL_EXPLOITATION" if payload.reason_code == "NSFW" else payload.reason_code
    report = await TrustSafetyService(session).create_report(
        current_user.id,
        CreateReportRequest(
            target_type="MESSAGE",
            target_id=message_id,
            category=cat,  # type: ignore[arg-type]
            description=payload.description,
        ),
        request=request,
    )
    return ApiResponse.ok({"report_id": str(report.id), "status": report.status})
