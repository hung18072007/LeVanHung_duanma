import json
import uuid
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Body, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.ai_studio.agents import AGENT_SPECS
from modules.ai_studio.schemas import (
    ActionExecutionOut,
    AgentInvokeOut,
    AgentInvokeRequest,
    AIChatRequest,
    AIMessageOut,
    AIPendingActionOut,
    AIThreadOut,
    ConfirmPendingActionRequest,
    CreateAIThreadRequest,
)
from modules.ai_studio.service import AIStudioService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/ai", tags=["AI Studio & Chatbot"])


@router.get("/agents", response_model=ApiResponse[list[dict[str, object]]])
async def list_agents(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ApiResponse[list[dict[str, object]]]:
    items: list[dict[str, object]] = []
    for spec in AGENT_SPECS.values():
        accessible = not spec.required_roles or current_user.role in spec.required_roles
        items.append(
            {
                "name": spec.name,
                "display_name": spec.display_name,
                "description": spec.description,
                "allowed_tools": list(spec.allowed_tools),
                "allowed_actions": list(spec.allowed_actions),
                "restricted": bool(spec.required_roles),
                "accessible": accessible,
            }
        )
    return ApiResponse.ok(items)


@router.post("/threads", response_model=ApiResponse[AIThreadOut])
async def create_thread(
    payload: CreateAIThreadRequest = Body(default_factory=CreateAIThreadRequest),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIThreadOut]:
    thread = await AIStudioService(session).create_thread(current_user.id, payload)
    return ApiResponse.ok(thread)


@router.get("/threads", response_model=ApiResponse[list[AIThreadOut]])
async def list_threads(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AIThreadOut]]:
    threads = await AIStudioService(session).list_threads(current_user.id)
    return ApiResponse.ok(threads)


@router.delete("/threads/{thread_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_thread(
    thread_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await AIStudioService(session).delete_thread(current_user.id, thread_id)
    return ApiResponse.ok({"deleted": True})


@router.get("/threads/{thread_id}/messages", response_model=ApiResponse[list[AIMessageOut]])
async def list_thread_messages(
    thread_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AIMessageOut]]:
    messages = await AIStudioService(session).list_messages(current_user.id, thread_id)
    return ApiResponse.ok(messages)


@router.post("/threads/{thread_id}/chat", response_model=None)
async def chat_in_thread(
    thread_id: uuid.UUID,
    payload: AIChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIMessageOut] | StreamingResponse:
    service = AIStudioService(session)
    if payload.stream:

        async def _event_stream() -> AsyncGenerator[str, None]:
            async for chunk in service.stream_chat_events(
                user_id=current_user.id, thread_id=thread_id, payload=payload
            ):
                event_name = chunk["event"]
                data_json = json.dumps(chunk["data"], ensure_ascii=False)
                yield f"event: {event_name}\ndata: {data_json}\n\n"

        return StreamingResponse(_event_stream(), media_type="text/event-stream")

    msg = await service.chat_in_thread(
        user_id=current_user.id, thread_id=thread_id, payload=payload
    )
    return ApiResponse.ok(msg)


@router.post("/agents/{agent_name}/invoke", response_model=ApiResponse[AgentInvokeOut])
async def invoke_agent(
    agent_name: str,
    payload: AgentInvokeRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AgentInvokeOut]:
    res = await AIStudioService(session).invoke_agent(
        user_id=current_user.id,
        user_role=current_user.role,
        agent_name=agent_name,
        payload=payload,
    )
    return ApiResponse.ok(res)


@router.get("/actions/pending", response_model=ApiResponse[list[AIPendingActionOut]])
async def list_pending_actions(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AIPendingActionOut]]:
    actions = await AIStudioService(session).list_pending_actions(current_user.id)
    return ApiResponse.ok(actions)


@router.post("/actions/{action_id}/confirm", response_model=ApiResponse[ActionExecutionOut])
async def confirm_pending_action(
    action_id: uuid.UUID,
    payload: ConfirmPendingActionRequest = Body(default_factory=ConfirmPendingActionRequest),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ActionExecutionOut]:
    out = await AIStudioService(session).confirm_action(
        user_id=current_user.id, action_id=action_id, payload=payload
    )
    return ApiResponse.ok(out)


@router.post("/actions/{action_id}/reject", response_model=ApiResponse[ActionExecutionOut])
async def reject_pending_action(
    action_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ActionExecutionOut]:
    out = await AIStudioService(session).reject_action(user_id=current_user.id, action_id=action_id)
    return ApiResponse.ok(out)
