import json
import uuid
from collections.abc import AsyncGenerator

from fastapi import APIRouter, Body, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.ai_studio.agents import AGENT_SPECS
from modules.ai_studio.creator_service import CreatorAssistantService
from modules.ai_studio.providers import list_allowed_models, resolve_default_provider_and_model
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
    CreatorCalendarRequest,
    CreatorCaptionsRequest,
    CreatorHashtagsRequest,
    CreatorIdeasRequest,
    CreatorRewriteRequest,
    CreatorScriptRequest,
    CreatorVideoPlanRequest,
    EditMessageRequest,
    IngestKnowledgeDocRequest,
    KnowledgeDocOut,
    UpdateConversationRequest,
    UpsertMemoryRequest,
    UserMemoryOut,
)
from modules.ai_studio.service import AIStudioService
from modules.ai_studio.tools import TOOL_REGISTRY
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(prefix="/ai", tags=["AI Studio & Chatbot"])


def _sse_stream(
    *,
    service: AIStudioService,
    user_id: uuid.UUID,
    user_role: str,
    thread_id: uuid.UUID,
    payload: AIChatRequest,
) -> StreamingResponse:
    async def _event_stream() -> AsyncGenerator[str, None]:
        yield f"event: meta\ndata: {json.dumps({'conversation_id': str(thread_id)})}\n\n"
        async for chunk in service.stream_chat_events(
            user_id=user_id,
            thread_id=thread_id,
            payload=payload,
            user_role=user_role,
        ):
            event_name = chunk["event"]
            data_json = json.dumps(chunk["data"], ensure_ascii=False)
            yield f"event: {event_name}\ndata: {data_json}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/models", response_model=ApiResponse[dict[str, object]])
async def list_ai_models(
    _: AuthenticatedUser = Depends(get_current_user),
) -> ApiResponse[dict[str, object]]:
    default_provider, default_model = resolve_default_provider_and_model()
    return ApiResponse.ok(
        {
            "default_provider": default_provider,
            "default_model": default_model,
            "models": list_allowed_models(),
        }
    )


@router.get("/tools", response_model=ApiResponse[list[dict[str, object]]])
async def list_ai_tools(
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> ApiResponse[list[dict[str, object]]]:
    items: list[dict[str, object]] = []
    for spec in TOOL_REGISTRY.values():
        accessible = not spec.required_roles or current_user.role in spec.required_roles
        items.append(
            {
                "name": spec.name,
                "description": spec.description,
                "required_roles": list(spec.required_roles),
                "mutating": spec.mutating,
                "requires_hitl_confirmation": spec.requires_hitl_confirmation,
                "timeout_seconds": spec.timeout_seconds,
                "accessible": accessible,
            }
        )
    return ApiResponse.ok(items)


# Conversations (Prompt 09) + Legacy /threads (Phase 4 compatibility)
@router.post("/conversations", response_model=ApiResponse[AIThreadOut])
async def create_conversation(
    payload: CreateAIThreadRequest = Body(default_factory=CreateAIThreadRequest),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIThreadOut]:
    thread = await AIStudioService(session).create_thread(current_user.id, payload)
    return ApiResponse.ok(thread)


@router.get("/conversations", response_model=ApiResponse[list[AIThreadOut]])
async def list_conversations(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None, max_length=120),
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AIThreadOut]]:
    threads = await AIStudioService(session).list_threads(
        current_user.id, status=status, q=q, limit=limit, offset=offset
    )
    return ApiResponse.ok(threads)


@router.get("/conversations/{conversation_id}", response_model=ApiResponse[AIThreadOut])
async def get_conversation(
    conversation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIThreadOut]:
    thread = await AIStudioService(session).get_thread_detail(current_user.id, conversation_id)
    return ApiResponse.ok(thread)


@router.patch("/conversations/{conversation_id}", response_model=ApiResponse[AIThreadOut])
async def update_conversation(
    conversation_id: uuid.UUID,
    payload: UpdateConversationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIThreadOut]:
    thread = await AIStudioService(session).update_thread(current_user.id, conversation_id, payload)
    return ApiResponse.ok(thread)


@router.delete("/conversations/{conversation_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await AIStudioService(session).delete_thread(current_user.id, conversation_id)
    return ApiResponse.ok({"deleted": True})


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ApiResponse[list[AIMessageOut]],
)
async def list_conversation_messages(
    conversation_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[AIMessageOut]]:
    messages = await AIStudioService(session).list_messages(
        current_user.id, conversation_id, limit=limit, offset=offset
    )
    return ApiResponse.ok(messages)


@router.post("/chat", response_model=None)
async def ai_chat(
    payload: AIChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]] | StreamingResponse:
    service = AIStudioService(session)
    target_id = payload.conversation_id
    if target_id is None:
        created = await service.create_thread(
            current_user.id,
            CreateAIThreadRequest(
                title=payload.message.strip()[:60] or "Hội thoại mới",
                model=payload.model,
            ),
        )
        target_id = created.id

    if payload.stream:
        return _sse_stream(
            service=service,
            user_id=current_user.id,
            user_role=current_user.role,
            thread_id=target_id,
            payload=payload,
        )

    msg = await service.chat_in_thread(
        user_id=current_user.id,
        thread_id=target_id,
        payload=payload,
        user_role=current_user.role,
    )
    return ApiResponse.ok(
        {
            "conversation_id": str(target_id),
            "message": msg.model_dump(mode="json"),
        }
    )


@router.post("/chat/stream", response_model=None)
async def ai_chat_stream(
    payload: AIChatRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    service = AIStudioService(session)
    target_id = payload.conversation_id
    if target_id is None:
        created = await service.create_thread(
            current_user.id,
            CreateAIThreadRequest(
                title=payload.message.strip()[:60] or "Hội thoại mới",
                model=payload.model,
            ),
        )
        target_id = created.id

    return _sse_stream(
        service=service,
        user_id=current_user.id,
        user_role=current_user.role,
        thread_id=target_id,
        payload=payload,
    )


@router.patch("/messages/{message_id}", response_model=ApiResponse[AIMessageOut])
async def edit_message(
    message_id: uuid.UUID,
    payload: EditMessageRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIMessageOut]:
    msg = await AIStudioService(session).edit_user_message(
        user_id=current_user.id,
        user_role=current_user.role,
        message_id=message_id,
        payload=payload,
    )
    return ApiResponse.ok(msg)


@router.post("/messages/{message_id}/regenerate", response_model=ApiResponse[AIMessageOut])
async def regenerate_message(
    message_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[AIMessageOut]:
    msg = await AIStudioService(session).regenerate_response(
        user_id=current_user.id,
        user_role=current_user.role,
        message_id=message_id,
    )
    return ApiResponse.ok(msg)


# Creator Assistant Studio (7 Specialized Tools)
@router.post("/creator/ideas", response_model=ApiResponse[dict[str, object]])
async def creator_ideas(
    payload: CreatorIdeasRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).generate_ideas(
        user_id=current_user.id,
        topic=payload.topic,
        platform=payload.platform,
        count=payload.count,
        model=payload.model,
    )
    return ApiResponse.ok(res)


@router.post("/creator/scripts", response_model=ApiResponse[dict[str, object]])
async def creator_scripts(
    payload: CreatorScriptRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).generate_script(
        user_id=current_user.id,
        topic=payload.topic,
        industry=payload.industry,
        audience=payload.audience,
        duration_sec=payload.duration_sec,
        style=payload.style,
        goal=payload.goal,
        language=payload.language,
        model=payload.model,
    )
    return ApiResponse.ok(res)


@router.post("/creator/captions", response_model=ApiResponse[dict[str, object]])
async def creator_captions(
    payload: CreatorCaptionsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).generate_captions(
        user_id=current_user.id,
        topic=payload.topic,
        caption_type=payload.caption_type,
        tone=payload.tone,
        model=payload.model,
    )
    return ApiResponse.ok(res)


@router.post("/creator/hashtags", response_model=ApiResponse[dict[str, object]])
async def creator_hashtags(
    payload: CreatorHashtagsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).generate_hashtags(
        user_id=current_user.id,
        topic=payload.topic,
        industry=payload.industry,
        audience=payload.audience,
        platform=payload.platform,
        model=payload.model,
    )
    return ApiResponse.ok(res)


@router.post("/creator/calendar", response_model=ApiResponse[dict[str, object]])
async def creator_calendar(
    payload: CreatorCalendarRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).generate_calendar(
        user_id=current_user.id,
        topic=payload.topic,
        platform=payload.platform,
        days=payload.days,
        save_to_db=payload.save_to_db,
        title=payload.title,
        model=payload.model,
    )
    return ApiResponse.ok(res)


@router.get("/creator/calendars", response_model=ApiResponse[list[dict[str, object]]])
async def creator_list_calendars(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[dict[str, object]]]:
    rows = await CreatorAssistantService(session).list_calendars(current_user.id)
    return ApiResponse.ok(rows)


@router.post("/creator/rewrite", response_model=ApiResponse[dict[str, object]])
async def creator_rewrite(
    payload: CreatorRewriteRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).rewrite_content(
        user_id=current_user.id,
        content=payload.content,
        mode=payload.mode,
        target_tone=payload.target_tone,
        target_language=payload.target_language,
        model=payload.model,
    )
    return ApiResponse.ok(res)


@router.post("/creator/video-plan", response_model=ApiResponse[dict[str, object]])
async def creator_video_plan(
    payload: CreatorVideoPlanRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    await AIStudioService(session)._ensure_ai_available(current_user.id, current_user.role)
    res = await CreatorAssistantService(session).generate_video_plan(
        user_id=current_user.id,
        concept=payload.concept,
        duration_sec=payload.duration_sec,
        model=payload.model,
    )
    return ApiResponse.ok(res)


# RAG Knowledge Documents
@router.post("/knowledge/documents", response_model=ApiResponse[KnowledgeDocOut])
async def create_knowledge_document(
    payload: IngestKnowledgeDocRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[KnowledgeDocOut]:
    doc = await AIStudioService(session).create_knowledge_document(
        current_user.id, current_user.role, payload
    )
    return ApiResponse.ok(doc)


@router.get("/knowledge/documents", response_model=ApiResponse[list[KnowledgeDocOut]])
async def list_knowledge_documents(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[KnowledgeDocOut]]:
    docs = await AIStudioService(session).list_knowledge_documents(
        current_user.id, current_user.role
    )
    return ApiResponse.ok(docs)


@router.get("/knowledge/documents/{doc_id}", response_model=ApiResponse[KnowledgeDocOut])
async def get_knowledge_document_status(
    doc_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[KnowledgeDocOut]:
    doc = await AIStudioService(session).get_document_status(
        current_user.id, current_user.role, doc_id
    )
    return ApiResponse.ok(doc)


@router.delete("/knowledge/documents/{doc_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_knowledge_document(
    doc_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await AIStudioService(session).delete_knowledge_document(
        current_user.id, current_user.role, doc_id
    )
    return ApiResponse.ok({"deleted": True})


# Consent-Based AI Memory
@router.get("/memories", response_model=ApiResponse[list[UserMemoryOut]])
async def list_memories(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[UserMemoryOut]]:
    rows = await AIStudioService(session).list_memories(current_user.id)
    return ApiResponse.ok(rows)


@router.post("/memories", response_model=ApiResponse[UserMemoryOut])
async def upsert_memory(
    payload: UpsertMemoryRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserMemoryOut]:
    row = await AIStudioService(session).upsert_memory(current_user.id, payload)
    return ApiResponse.ok(row)


@router.delete("/memories/{memory_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_memory(
    memory_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await AIStudioService(session).delete_memory(current_user.id, memory_id)
    return ApiResponse.ok({"deleted": True})


# Usage & Limits
@router.get("/usage/me", response_model=ApiResponse[dict[str, object]])
async def get_my_ai_usage(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    stats = await AIStudioService(session).get_my_usage(current_user.id, current_user.role)
    return ApiResponse.ok(stats)


@router.get("/usage/limits", response_model=ApiResponse[dict[str, object]])
async def get_ai_limits(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, object]]:
    limits = await AIStudioService(session).get_limits_summary(current_user.role)
    return ApiResponse.ok(limits)


# Legacy Phase 4 Routes (Preserved intact for backward compatibility)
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
        return _sse_stream(
            service=service,
            user_id=current_user.id,
            user_role=current_user.role,
            thread_id=thread_id,
            payload=payload,
        )

    msg = await service.chat_in_thread(
        user_id=current_user.id,
        thread_id=thread_id,
        payload=payload,
        user_role=current_user.role,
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
