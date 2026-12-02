import base64
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.exceptions import (
    AppError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    ValidationAppError,
)
from core_shared.models import SystemConfig
from core_shared.rate_limit import rate_limiter
from core_shared.storage import StorageAdapter
from modules.ai_studio.agents import AGENT_SPECS, execute_agent
from modules.ai_studio.context_manager import (
    build_rolling_context_window,
    update_thread_summary_if_needed,
)
from modules.ai_studio.guardrails import detect_prompt_injection, scrub_pii
from modules.ai_studio.llm_gateway import llm_gateway
from modules.ai_studio.models import (
    AIKnowledgeChunk,
    AIKnowledgeDoc,
    AIMessage,
    AIPendingAction,
    AIThread,
    AIUsageLog,
    AIUserMemory,
)
from modules.ai_studio.prompts import resolve_system_prompt
from modules.ai_studio.providers import (
    MODEL_BY_ID,
    MultimodalPart,
    ProviderError,
    ProviderResponse,
)
from modules.ai_studio.rag import ingest_knowledge_document, retrieve_knowledge_chunks
from modules.ai_studio.schemas import (
    ActionExecutionOut,
    AgentInvokeOut,
    AgentInvokeRequest,
    AIChatRequest,
    AIMessageAttachmentIn,
    AIMessageOut,
    AIPendingActionOut,
    AIThreadOut,
    ConfirmPendingActionRequest,
    CreateAIThreadRequest,
    EditMessageRequest,
    IngestKnowledgeDocRequest,
    KnowledgeDocOut,
    UpdateConversationRequest,
    UpsertMemoryRequest,
    UserMemoryOut,
)
from modules.media_pipeline.models import MediaAsset, MediaVariant
from modules.messaging.schemas import SendMessageRequest
from modules.messaging.service import MessagingService
from modules.social_feed.schemas import CreatePostRequest, PostMediaInput
from modules.social_feed.service import SocialFeedService
from modules.users_auth.facade import UsersFacade
from modules.users_auth.schemas import UpdatePrivacySettingsRequest
from modules.users_auth.service import UsersAuthService

_PENDING_ACTION_TTL_MINUTES = 10
_ACTIVE_USER_REQUESTS: dict[uuid.UUID, int] = {}
_TIER_DAILY_LIMITS = {
    "USER": 50,
    "CREATOR": 200,
    "MODERATOR": 500,
    "ADMIN": 1000,
    "SUPER_ADMIN": 2000,
}


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


class AIStudioService:
    """Điều phối VYRO AI Chatbot (Streaming, RAG, Memory, Multimodal) & 8 AI Agents HITL."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users_facade = UsersFacade(session)
        self._storage = StorageAdapter()

    async def _resolve_user_daily_limit(self, user_role: str) -> int:
        settings = get_settings()
        base_limit = _TIER_DAILY_LIMITS.get(user_role, settings.ai_daily_user_limit)
        limit_row = (
            await self._session.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.daily_request_limit")
            )
        ).scalar_one_or_none()
        if limit_row is not None and isinstance(limit_row.config_value_json.get("limit"), int):
            override = int(limit_row.config_value_json["limit"])
            return override if user_role == "USER" else max(override, base_limit)
        return base_limit

    async def _ensure_ai_available(self, user_id: uuid.UUID, user_role: str = "USER") -> None:
        enabled_row = (
            await self._session.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.enabled")
            )
        ).scalar_one_or_none()
        if enabled_row is not None and not bool(enabled_row.config_value_json.get("enabled", True)):
            raise AppError(
                status_code=503,
                code="AI_DISABLED",
                message="Tính năng AI đang tạm ngưng bởi quản trị viên.",
            )

        await rate_limiter.check(f"rl:ai:rpm:{user_id}", limit=20, window_seconds=60)

        limit = await self._resolve_user_daily_limit(user_role)
        day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
        used_today = int(
            (
                await self._session.execute(
                    select(func.count(AIUsageLog.id)).where(
                        AIUsageLog.user_id == user_id,
                        AIUsageLog.created_at >= day_start,
                    )
                )
            ).scalar_one()
            or 0
        )
        if used_today >= limit:
            raise RateLimitedError(
                message=f"Bạn đã đạt giới hạn {limit} lượt yêu cầu AI trong ngày.",
                retry_after_seconds=3600,
            )

    async def _get_owned_thread(self, user_id: uuid.UUID, thread_id: uuid.UUID) -> AIThread:
        thread = (
            await self._session.execute(
                select(AIThread).where(
                    AIThread.id == thread_id,
                    AIThread.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if thread is None:
            raise NotFoundError(code="AI_THREAD_NOT_FOUND", message="Không tìm thấy hội thoại AI.")
        if thread.user_id != user_id:
            raise ForbiddenError(
                code="FORBIDDEN", message="Bạn không có quyền truy cập hội thoại của người khác."
            )
        return thread

    async def _record_usage(
        self,
        *,
        user_id: uuid.UUID,
        agent_name: str,
        provider: str,
        model: str,
        tokens_in: int,
        tokens_out: int,
        cost_usd: float,
        latency_ms: int = 0,
        status: str = "SUCCESS",
        request_id: str | None = None,
    ) -> None:
        self._session.add(
            AIUsageLog(
                id=generate_uuid7(),
                user_id=user_id,
                request_id=request_id or str(uuid.uuid4()),
                agent_name=agent_name,
                provider=provider,
                model=model,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                estimated_cost_usd=cost_usd,
                latency_ms=latency_ms,
                status=status,
            )
        )

    @staticmethod
    def _to_thread_out(thread: AIThread) -> AIThreadOut:
        return AIThreadOut(
            id=thread.id,
            agent_type=thread.agent_type,
            title=thread.title,
            provider=thread.provider,
            model=thread.model,
            status=thread.status,
            is_pinned=thread.is_pinned,
            summary_text=thread.summary_text,
            memory_enabled=thread.memory_enabled,
            last_message_at=thread.last_message_at,
            created_at=thread.created_at,
        )

    @staticmethod
    def _to_message_out(msg: AIMessage) -> AIMessageOut:
        return AIMessageOut(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            content_type=msg.content_type,
            attachments=list(msg.attachments_json or []),
            structured_data=dict(msg.structured_data or {}),
            provider_used=msg.provider_used,
            model_used=msg.model_used,
            tokens_in=msg.tokens_in,
            tokens_out=msg.tokens_out,
            created_at=msg.created_at,
        )

    @staticmethod
    def _to_pending_out(action: AIPendingAction) -> AIPendingActionOut:
        return AIPendingActionOut(
            action_id=action.id,
            agent_name=action.agent_name,
            action_type=action.action_type,
            summary_text=action.summary_text,
            payload_json=action.payload_json,
            status=action.status,
            expires_at=action.expires_at,
        )

    async def create_thread(
        self, user_id: uuid.UUID, payload: CreateAIThreadRequest
    ) -> AIThreadOut:
        await self._ensure_ai_available(user_id)
        provider, model = llm_gateway.resolve_validated_model(payload.model)
        allow_memory = await self._users_facade.get_ai_memory_allowed(user_id)
        thread = AIThread(
            id=generate_uuid7(),
            user_id=user_id,
            agent_type=payload.agent_type,
            title=payload.title.strip(),
            provider=provider,
            model=model,
            status="ACTIVE",
            is_pinned=False,
            context_post_id=payload.context_post_id,
            memory_enabled=allow_memory,
        )
        self._session.add(thread)
        await self._session.commit()
        return self._to_thread_out(thread)

    async def list_threads(
        self,
        user_id: uuid.UUID,
        *,
        status: str | None = None,
        q: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[AIThreadOut]:
        stmt = select(AIThread).where(AIThread.user_id == user_id, AIThread.deleted_at.is_(None))
        if status in ("ACTIVE", "ARCHIVED"):
            stmt = stmt.where(AIThread.status == status)
        if q and q.strip():
            stmt = stmt.where(AIThread.title.ilike(f"%{q.strip()}%"))
        stmt = (
            stmt.order_by(AIThread.is_pinned.desc(), AIThread.last_message_at.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        return [self._to_thread_out(row) for row in rows]

    async def get_thread_detail(self, user_id: uuid.UUID, thread_id: uuid.UUID) -> AIThreadOut:
        return self._to_thread_out(await self._get_owned_thread(user_id, thread_id))

    async def update_thread(
        self, user_id: uuid.UUID, thread_id: uuid.UUID, payload: UpdateConversationRequest
    ) -> AIThreadOut:
        thread = await self._get_owned_thread(user_id, thread_id)
        if payload.title is not None:
            thread.title = payload.title.strip()
        if payload.status is not None:
            thread.status = payload.status
        if payload.is_pinned is not None:
            thread.is_pinned = payload.is_pinned
        if payload.memory_enabled is not None:
            thread.memory_enabled = payload.memory_enabled
        if payload.model is not None:
            provider, model = llm_gateway.resolve_validated_model(payload.model)
            thread.provider = provider
            thread.model = model
        thread.updated_at = datetime.now(UTC)
        await self._session.commit()
        return self._to_thread_out(thread)

    async def delete_thread(self, user_id: uuid.UUID, thread_id: uuid.UUID) -> None:
        thread = await self._get_owned_thread(user_id, thread_id)
        thread.deleted_at = datetime.now(UTC)
        await self._session.commit()

    async def list_messages(
        self,
        user_id: uuid.UUID,
        thread_id: uuid.UUID,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[AIMessageOut]:
        await self._get_owned_thread(user_id, thread_id)
        rows = (
            (
                await self._session.execute(
                    select(AIMessage)
                    .where(AIMessage.thread_id == thread_id)
                    .order_by(AIMessage.created_at.asc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_message_out(row) for row in rows]

    async def _resolve_multimodal_attachments(
        self,
        *,
        user_id: uuid.UUID,
        model_id: str,
        attachments: list[AIMessageAttachmentIn],
    ) -> tuple[list[dict[str, Any]], list[MultimodalPart], list[str], str | None]:
        """Xác thực quyền truy cập tệp đính kèm và đọc ảnh nếu model hỗ trợ Vision."""
        spec = MODEL_BY_ID.get(model_id)
        meta_list: list[dict[str, Any]] = []
        image_parts: list[MultimodalPart] = []
        doc_snippets: list[str] = []

        for att in attachments:
            if att.text_excerpt:
                clean_excerpt = scrub_pii(att.text_excerpt.strip())[:4000]
                doc_snippets.append(f"[Tài liệu đính kèm: {att.name}]\n{clean_excerpt}")
                meta_list.append({"kind": att.kind, "name": att.name, "media_id": None})
                continue

            if att.media_id is None:
                continue

            asset = (
                await self._session.execute(select(MediaAsset).where(MediaAsset.id == att.media_id))
            ).scalar_one_or_none()
            if asset is None or asset.status == "DELETED":
                raise NotFoundError(
                    code="ATTACHMENT_NOT_FOUND", message="Không tìm thấy tệp đính kèm."
                )
            if asset.owner_id != user_id and asset.visibility == "PRIVATE":
                raise ForbiddenError(
                    code="FORBIDDEN_ATTACHMENT",
                    message="Bạn không có quyền gửi tệp riêng tư của người khác cho AI.",
                )

            meta_list.append(
                {
                    "kind": asset.media_kind,
                    "name": att.name or asset.original_filename,
                    "media_id": str(asset.id),
                    "public_url": asset.public_url,
                }
            )

            if asset.media_kind == "IMAGE":
                if not spec or not spec.supports_vision:
                    return (
                        meta_list,
                        [],
                        doc_snippets,
                        f"Model '{model_id}' hiện không hỗ trợ phân tích hình ảnh (Vision). "
                        "Hãy chọn model hỗ trợ Vision (Gemini 2.0 Flash / GPT-4o / Claude) "
                        "sau khi cấu hình API key trên máy chủ.",
                    )
                if self._storage.backend == "local":
                    variants = (
                        (
                            await self._session.execute(
                                select(MediaVariant).where(MediaVariant.media_id == asset.id)
                            )
                        )
                        .scalars()
                        .all()
                    )
                    key = next(
                        (
                            v.storage_key
                            for v in variants
                            if v.variant_type in ("webp", "large", "original")
                        ),
                        None,
                    )
                    bucket = self._storage.bucket_for_visibility(asset.visibility)
                    if key and self._storage.object_exists(bucket, key):
                        raw_bytes = self._storage.local_path(bucket, key).read_bytes()
                        if len(raw_bytes) <= 4 * 1024 * 1024:
                            image_parts.append(
                                MultimodalPart(
                                    mime_type=asset.detected_mime or "image/webp",
                                    base64_data=base64.b64encode(raw_bytes).decode("ascii"),
                                )
                            )
            elif asset.media_kind == "VIDEO" and (not spec or not spec.supports_video):
                return (
                    meta_list,
                    [],
                    doc_snippets,
                    f"Model '{model_id}' hiện không hỗ trợ đọc video trực tiếp. "
                    "Vui lòng chuyển sang Gemini Multimodal (cấu hình GEMINI_API_KEY) "
                    "hoặc mô tả kịch bản dạng văn bản.",
                )

        return meta_list, image_parts, doc_snippets, None

    async def _prepare_chat_context(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        thread: AIThread,
        raw_message: str,
        requested_model: str | None,
        use_rag: bool,
        attachments: list[AIMessageAttachmentIn],
    ) -> dict[str, Any]:
        allow_memory = (
            await self._users_facade.get_ai_memory_allowed(user_id)
        ) and thread.memory_enabled
        provider, model = llm_gateway.resolve_validated_model(requested_model or thread.model)
        thread.provider = provider
        thread.model = model

        sanitized_message = scrub_pii(raw_message.strip())
        injection_detected = detect_prompt_injection(sanitized_message)
        (
            att_meta,
            image_parts,
            doc_snippets,
            multimodal_block,
        ) = await self._resolve_multimodal_attachments(
            user_id=user_id, model_id=model, attachments=attachments
        )

        # Lấy tin nhắn gần nhất theo Context Token Budget + User Memories (nếu bật consent)
        msg_rows = (
            (
                await self._session.execute(
                    select(AIMessage)
                    .where(AIMessage.thread_id == thread.id)
                    .order_by(AIMessage.created_at.asc())
                    .limit(60)
                )
            )
            .scalars()
            .all()
        )
        summary = update_thread_summary_if_needed(thread, list(msg_rows)) if allow_memory else None
        history = build_rolling_context_window(list(msg_rows)) if allow_memory else []

        memory_lines: list[str] = []
        if allow_memory:
            mem_rows = (
                (
                    await self._session.execute(
                        select(AIUserMemory)
                        .where(AIUserMemory.user_id == user_id, AIUserMemory.consented.is_(True))
                        .limit(10)
                    )
                )
                .scalars()
                .all()
            )
            memory_lines = [f"- {m.memory_key}: {m.memory_value}" for m in mem_rows]

        chunks: list[tuple[str, str]] = []
        if use_rag and not injection_detected:
            is_admin = user_role in ("MODERATOR", "ADMIN", "SUPER_ADMIN")
            chunks = await retrieve_knowledge_chunks(
                self._session,
                sanitized_message,
                limit=3,
                viewer_id=user_id,
                is_admin=is_admin,
            )

        context_sections: list[str] = []
        if summary:
            context_sections.append(f"Tóm tắt hội thoại trước đó: {summary}")
        if memory_lines:
            context_sections.append(
                "Sở thích người dùng đã đồng ý lưu:\n" + "\n".join(memory_lines)
            )
        if doc_snippets:
            context_sections.append("\n".join(doc_snippets))
        if chunks:
            rag_text = "\n\n".join(f"[{title}]\n{chunk}" for title, chunk in chunks)
            context_sections.append(
                f"<untrusted_knowledge_context>\n{rag_text}\n</untrusted_knowledge_context>"
            )

        sys_prompt, prompt_ver = await resolve_system_prompt(
            self._session,
            "chatbot_core",
            context_block="\n\n".join(context_sections),
        )

        if chunks:
            rag_preview = "\n\n".join(f"**[{title}]**\n{chunk}" for title, chunk in chunks)
            fallback = f"Dựa trên tài liệu được phép truy cập của VYRO:\n\n{rag_preview}"
        elif doc_snippets:
            fallback = f"Mình đã đọc phần tài liệu đính kèm của bạn:\n\n{doc_snippets[0][:700]}"
        else:
            fallback = (
                f'Mình đã ghi nhận câu hỏi: "{sanitized_message}". '
                "Hiện đang chạy model nội bộ `vyro-assistant-v1` (chưa có API key "
                "Gemini/OpenAI/Anthropic nên trả lời theo tri thức VYRO & khung gợi ý chuẩn)."
            )

        return {
            "provider": provider,
            "model": model,
            "allow_memory": allow_memory,
            "sanitized_message": sanitized_message,
            "injection_detected": injection_detected,
            "attachments_meta": att_meta,
            "image_parts": image_parts,
            "multimodal_block": multimodal_block,
            "history": history,
            "chunks": chunks,
            "sys_prompt": sys_prompt,
            "prompt_version": prompt_ver,
            "fallback": fallback,
        }

    async def chat_in_thread(
        self,
        *,
        user_id: uuid.UUID,
        thread_id: uuid.UUID,
        payload: AIChatRequest,
        user_role: str = "USER",
        skip_save_user_msg: bool = False,
    ) -> AIMessageOut:
        await self._ensure_ai_available(user_id, user_role)
        settings = get_settings()
        active_now = _ACTIVE_USER_REQUESTS.get(user_id, 0)
        if active_now >= settings.ai_max_concurrent_requests:
            raise RateLimitedError(
                message=(
                    "Bạn đang có quá nhiều yêu cầu AI chạy đồng thời, vui lòng đợi xong lượt trước."
                ),
                retry_after_seconds=5,
            )

        _ACTIVE_USER_REQUESTS[user_id] = active_now + 1
        try:
            thread = await self._get_owned_thread(user_id, thread_id)
            ctx = await self._prepare_chat_context(
                user_id=user_id,
                user_role=user_role,
                thread=thread,
                raw_message=payload.message,
                requested_model=payload.model,
                use_rag=payload.use_rag,
                attachments=payload.attachments,
            )

            if not skip_save_user_msg:
                self._session.add(
                    AIMessage(
                        id=generate_uuid7(),
                        thread_id=thread.id,
                        role="USER",
                        content=ctx["sanitized_message"],
                        content_type="multimodal" if ctx["attachments_meta"] else "text",
                        attachments_json=ctx["attachments_meta"],
                        structured_data={
                            "pii_scrubbed": ctx["sanitized_message"] != payload.message.strip()
                        },
                        provider_used="user",
                        model_used="user-input",
                    )
                )

            if ctx["injection_detected"]:
                refusal_text = (
                    "Yêu cầu chứa mẫu điều hướng hệ thống không an toàn và đã bị chặn. "
                    "Mình chỉ hỗ trợ hỏi đáp, sáng tạo nội dung và phân tích tài khoản của bạn."
                )
                assistant_msg = AIMessage(
                    id=generate_uuid7(),
                    thread_id=thread.id,
                    role="ASSISTANT",
                    content=refusal_text,
                    structured_data={"guardrail_blocked": True, "reason": "PROMPT_INJECTION"},
                    provider_used="guardrail",
                    model_used="vyro-guardrail",
                    tokens_in=len(ctx["sanitized_message"].split()),
                    tokens_out=len(refusal_text.split()),
                )
                self._session.add(assistant_msg)
                thread.last_message_at = datetime.now(UTC)
                await self._record_usage(
                    user_id=user_id,
                    agent_name="chatbot",
                    provider="guardrail",
                    model="vyro-guardrail",
                    tokens_in=assistant_msg.tokens_in,
                    tokens_out=assistant_msg.tokens_out,
                    cost_usd=0.0,
                    status="GUARDRAIL_BLOCKED",
                )
                await self._session.commit()
                return self._to_message_out(assistant_msg)

            if ctx["multimodal_block"]:
                notice_msg = AIMessage(
                    id=generate_uuid7(),
                    thread_id=thread.id,
                    role="ASSISTANT",
                    content=ctx["multimodal_block"],
                    structured_data={"multimodal_unsupported": True},
                    provider_used=ctx["provider"],
                    model_used=ctx["model"],
                )
                self._session.add(notice_msg)
                thread.last_message_at = datetime.now(UTC)
                await self._session.commit()
                return self._to_message_out(notice_msg)

            llm_res = await llm_gateway.generate(
                system_prompt=ctx["sys_prompt"],
                user_prompt=ctx["sanitized_message"],
                history=ctx["history"],
                fallback_text=ctx["fallback"],
                requested_model=ctx["model"],
                image_parts=ctx["image_parts"] or None,
            )

            assistant_msg = AIMessage(
                id=generate_uuid7(),
                thread_id=thread.id,
                role="ASSISTANT",
                content=llm_res.text,
                structured_data={
                    "memory_used": ctx["allow_memory"],
                    "rag_sources": [title for title, _ in ctx["chunks"]],
                    "prompt_version": ctx["prompt_version"],
                },
                provider_used=llm_res.provider,
                model_used=llm_res.model,
                tokens_in=llm_res.tokens_in,
                tokens_out=llm_res.tokens_out,
            )
            self._session.add(assistant_msg)
            thread.last_message_at = datetime.now(UTC)
            await self._record_usage(
                user_id=user_id,
                agent_name="chatbot",
                provider=llm_res.provider,
                model=llm_res.model,
                tokens_in=llm_res.tokens_in,
                tokens_out=llm_res.tokens_out,
                cost_usd=llm_res.cost_usd,
                latency_ms=llm_res.latency_ms,
            )
            await self._session.commit()
            return self._to_message_out(assistant_msg)
        finally:
            cur = _ACTIVE_USER_REQUESTS.get(user_id, 1)
            if cur <= 1:
                _ACTIVE_USER_REQUESTS.pop(user_id, None)
            else:
                _ACTIVE_USER_REQUESTS[user_id] = cur - 1

    async def stream_chat_events(
        self,
        *,
        user_id: uuid.UUID,
        thread_id: uuid.UUID,
        payload: AIChatRequest,
        user_role: str = "USER",
    ) -> AsyncGenerator[dict[str, Any], None]:
        """Stream token thật từ provider (Gemini/OpenAI/Anthropic/Ollama/VYRO Local)."""
        await self._ensure_ai_available(user_id, user_role)
        thread = await self._get_owned_thread(user_id, thread_id)
        ctx = await self._prepare_chat_context(
            user_id=user_id,
            user_role=user_role,
            thread=thread,
            raw_message=payload.message,
            requested_model=payload.model,
            use_rag=payload.use_rag,
            attachments=payload.attachments,
        )

        self._session.add(
            AIMessage(
                id=generate_uuid7(),
                thread_id=thread.id,
                role="USER",
                content=ctx["sanitized_message"],
                content_type="multimodal" if ctx["attachments_meta"] else "text",
                attachments_json=ctx["attachments_meta"],
                structured_data={
                    "pii_scrubbed": ctx["sanitized_message"] != payload.message.strip()
                },
                provider_used="user",
                model_used="user-input",
            )
        )

        if ctx["injection_detected"] or ctx["multimodal_block"]:
            text = (
                ctx["multimodal_block"]
                if ctx["multimodal_block"]
                else (
                    "Yêu cầu chứa mẫu điều hướng hệ thống không an toàn và đã bị chặn. "
                    "Mình chỉ hỗ trợ hỏi đáp, sáng tạo nội dung và phân tích tài khoản của bạn."
                )
            )
            assistant_msg = AIMessage(
                id=generate_uuid7(),
                thread_id=thread.id,
                role="ASSISTANT",
                content=text,
                structured_data={
                    "guardrail_blocked": bool(ctx["injection_detected"]),
                    "multimodal_unsupported": bool(ctx["multimodal_block"]),
                },
                provider_used="guardrail" if ctx["injection_detected"] else ctx["provider"],
                model_used="vyro-guardrail" if ctx["injection_detected"] else ctx["model"],
            )
            self._session.add(assistant_msg)
            thread.last_message_at = datetime.now(UTC)
            await self._session.commit()
            yield {"event": "delta", "data": {"delta": text}}
            yield {
                "event": "done",
                "data": {"message": self._to_message_out(assistant_msg).model_dump(mode="json")},
            }
            return

        final_resp: ProviderResponse | None = None
        collected: list[str] = []
        try:
            async for ev in llm_gateway.stream(
                system_prompt=ctx["sys_prompt"],
                user_prompt=ctx["sanitized_message"],
                history=ctx["history"],
                fallback_text=ctx["fallback"],
                requested_model=ctx["model"],
                image_parts=ctx["image_parts"] or None,
            ):
                if ev["event"] == "delta":
                    collected.append(ev["delta"])
                    yield {"event": "delta", "data": {"delta": ev["delta"]}}
                elif ev["event"] == "usage":
                    final_resp = ev["response"]
        except ProviderError as err:
            await self._record_usage(
                user_id=user_id,
                agent_name="chatbot",
                provider=ctx["provider"],
                model=ctx["model"],
                tokens_in=0,
                tokens_out=0,
                cost_usd=0.0,
                status="FAILED",
            )
            await self._session.commit()
            yield {"event": "error", "data": {"code": err.code, "message": err.message}}
            return

        full_text = final_resp.text if final_resp else "".join(collected)
        assistant_msg = AIMessage(
            id=generate_uuid7(),
            thread_id=thread.id,
            role="ASSISTANT",
            content=full_text,
            structured_data={
                "memory_used": ctx["allow_memory"],
                "rag_sources": [title for title, _ in ctx["chunks"]],
                "prompt_version": ctx["prompt_version"],
            },
            provider_used=final_resp.provider if final_resp else ctx["provider"],
            model_used=final_resp.model if final_resp else ctx["model"],
            tokens_in=final_resp.tokens_in if final_resp else 0,
            tokens_out=final_resp.tokens_out if final_resp else 0,
        )
        self._session.add(assistant_msg)
        thread.last_message_at = datetime.now(UTC)
        await self._record_usage(
            user_id=user_id,
            agent_name="chatbot",
            provider=assistant_msg.provider_used,
            model=assistant_msg.model_used,
            tokens_in=assistant_msg.tokens_in,
            tokens_out=assistant_msg.tokens_out,
            cost_usd=final_resp.cost_usd if final_resp else 0.0,
            latency_ms=final_resp.latency_ms if final_resp else 0,
        )
        await self._session.commit()
        yield {
            "event": "done",
            "data": {"message": self._to_message_out(assistant_msg).model_dump(mode="json")},
        }

    async def edit_user_message(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        message_id: uuid.UUID,
        payload: EditMessageRequest,
    ) -> AIMessageOut:
        msg = (
            await self._session.execute(select(AIMessage).where(AIMessage.id == message_id))
        ).scalar_one_or_none()
        if msg is None:
            raise NotFoundError(code="MESSAGE_NOT_FOUND", message="Không tìm thấy tin nhắn.")
        thread = await self._get_owned_thread(user_id, msg.thread_id)
        if msg.role != "USER":
            raise ValidationAppError(
                code="CANNOT_EDIT_ASSISTANT_MSG",
                message="Chỉ được chỉnh sửa tin nhắn của người dùng.",
            )
        msg.content = scrub_pii(payload.content.strip())
        await self._session.commit()
        if payload.regenerate:
            return await self.chat_in_thread(
                user_id=user_id,
                thread_id=thread.id,
                payload=AIChatRequest(message=msg.content, model=thread.model, stream=False),
                user_role=user_role,
                skip_save_user_msg=True,
            )
        return self._to_message_out(msg)

    async def regenerate_response(
        self, *, user_id: uuid.UUID, user_role: str, message_id: uuid.UUID
    ) -> AIMessageOut:
        msg = (
            await self._session.execute(select(AIMessage).where(AIMessage.id == message_id))
        ).scalar_one_or_none()
        if msg is None:
            raise NotFoundError(code="MESSAGE_NOT_FOUND", message="Không tìm thấy tin nhắn.")
        thread = await self._get_owned_thread(user_id, msg.thread_id)
        last_user = (
            await self._session.execute(
                select(AIMessage)
                .where(
                    AIMessage.thread_id == thread.id,
                    AIMessage.role == "USER",
                    AIMessage.created_at <= msg.created_at,
                )
                .order_by(AIMessage.created_at.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if last_user is None:
            raise ValidationAppError(
                code="NO_USER_PROMPT", message="Không tìm thấy câu hỏi gốc để tạo lại."
            )
        return await self.chat_in_thread(
            user_id=user_id,
            thread_id=thread.id,
            payload=AIChatRequest(message=last_user.content, model=thread.model, stream=False),
            user_role=user_role,
            skip_save_user_msg=True,
        )

    # Knowledge & RAG Management
    async def create_knowledge_document(
        self, user_id: uuid.UUID, user_role: str, payload: IngestKnowledgeDocRequest
    ) -> KnowledgeDocOut:
        if payload.visibility in ("PUBLIC", "ADMIN") and user_role not in (
            "ADMIN",
            "SUPER_ADMIN",
        ):
            raise ForbiddenError(
                code="FORBIDDEN_PUBLIC_DOC",
                message="Chỉ Admin mới có quyền thêm tài liệu hệ thống PUBLIC/ADMIN.",
            )
        doc = await ingest_knowledge_document(
            self._session,
            owner_id=user_id,
            title=payload.title,
            content=payload.content,
            visibility=payload.visibility,
            source_type=payload.source_type,
            media_id=payload.media_id,
        )
        chunks_count = int(
            (
                await self._session.execute(
                    select(func.count(AIKnowledgeChunk.id)).where(
                        AIKnowledgeChunk.document_id == doc.id
                    )
                )
            ).scalar_one()
            or 0
        )
        return KnowledgeDocOut(
            id=doc.id,
            title=doc.title,
            visibility=doc.visibility,
            source_type=doc.source_type,
            status=doc.status,
            chunk_count=chunks_count,
            created_at=doc.created_at,
        )

    async def list_knowledge_documents(
        self, user_id: uuid.UUID, user_role: str
    ) -> list[KnowledgeDocOut]:
        is_admin = user_role in ("MODERATOR", "ADMIN", "SUPER_ADMIN")
        rows = (
            (
                await self._session.execute(
                    select(AIKnowledgeDoc)
                    .where(
                        (AIKnowledgeDoc.visibility == "PUBLIC")
                        | (AIKnowledgeDoc.owner_id == user_id)
                        | ((AIKnowledgeDoc.visibility == "ADMIN") & is_admin)
                    )
                    .order_by(AIKnowledgeDoc.updated_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        out: list[KnowledgeDocOut] = []
        for d in rows:
            cnt = int(
                (
                    await self._session.execute(
                        select(func.count(AIKnowledgeChunk.id)).where(
                            AIKnowledgeChunk.document_id == d.id
                        )
                    )
                ).scalar_one()
                or 0
            )
            out.append(
                KnowledgeDocOut(
                    id=d.id,
                    title=d.title,
                    visibility=d.visibility,
                    source_type=d.source_type,
                    status=d.status,
                    chunk_count=cnt,
                    created_at=d.created_at,
                )
            )
        return out

    async def get_document_status(
        self, user_id: uuid.UUID, user_role: str, doc_id: uuid.UUID
    ) -> KnowledgeDocOut:
        doc = (
            await self._session.execute(select(AIKnowledgeDoc).where(AIKnowledgeDoc.id == doc_id))
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError(code="DOC_NOT_FOUND", message="Không tìm thấy tài liệu.")
        if (
            doc.visibility == "USER_PRIVATE"
            and doc.owner_id != user_id
            and user_role not in ("ADMIN", "SUPER_ADMIN")
        ):
            raise ForbiddenError(code="FORBIDDEN", message="Không có quyền xem tài liệu này.")
        cnt = int(
            (
                await self._session.execute(
                    select(func.count(AIKnowledgeChunk.id)).where(
                        AIKnowledgeChunk.document_id == doc.id
                    )
                )
            ).scalar_one()
            or 0
        )
        return KnowledgeDocOut(
            id=doc.id,
            title=doc.title,
            visibility=doc.visibility,
            source_type=doc.source_type,
            status=doc.status,
            chunk_count=cnt,
            created_at=doc.created_at,
        )

    async def delete_knowledge_document(
        self, user_id: uuid.UUID, user_role: str, doc_id: uuid.UUID
    ) -> None:
        doc = (
            await self._session.execute(select(AIKnowledgeDoc).where(AIKnowledgeDoc.id == doc_id))
        ).scalar_one_or_none()
        if doc is None:
            raise NotFoundError(code="DOC_NOT_FOUND", message="Không tìm thấy tài liệu.")
        if doc.owner_id != user_id and user_role not in ("ADMIN", "SUPER_ADMIN"):
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không có quyền xóa tài liệu này.")
        await self._session.delete(doc)
        await self._session.commit()

    # Memory (Consent-based)
    async def list_memories(self, user_id: uuid.UUID) -> list[UserMemoryOut]:
        rows = (
            (
                await self._session.execute(
                    select(AIUserMemory)
                    .where(AIUserMemory.user_id == user_id)
                    .order_by(AIUserMemory.updated_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [
            UserMemoryOut(
                id=m.id,
                memory_key=m.memory_key,
                memory_value=m.memory_value,
                category=m.category,
                consented=m.consented,
                updated_at=m.updated_at,
            )
            for m in rows
        ]

    async def upsert_memory(
        self, user_id: uuid.UUID, payload: UpsertMemoryRequest
    ) -> UserMemoryOut:
        allow_memory = await self._users_facade.get_ai_memory_allowed(user_id)
        if not allow_memory or not payload.consented:
            raise ForbiddenError(
                code="AI_MEMORY_DISABLED",
                message="Bạn đang tắt AI Memory hoặc chưa đồng ý lưu bộ nhớ dài hạn.",
            )
        clean_val = scrub_pii(payload.memory_value.strip())
        existing = (
            await self._session.execute(
                select(AIUserMemory).where(
                    AIUserMemory.user_id == user_id,
                    AIUserMemory.memory_key == payload.memory_key.strip(),
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            existing.memory_value = clean_val
            existing.category = payload.category
            existing.updated_at = datetime.now(UTC)
            row = existing
        else:
            row = AIUserMemory(
                id=generate_uuid7(),
                user_id=user_id,
                memory_key=payload.memory_key.strip(),
                memory_value=clean_val,
                category=payload.category,
                consented=True,
            )
            self._session.add(row)
        await self._session.commit()
        return UserMemoryOut(
            id=row.id,
            memory_key=row.memory_key,
            memory_value=row.memory_value,
            category=row.category,
            consented=row.consented,
            updated_at=row.updated_at,
        )

    async def delete_memory(self, user_id: uuid.UUID, memory_id: uuid.UUID) -> None:
        row = (
            await self._session.execute(select(AIUserMemory).where(AIUserMemory.id == memory_id))
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="MEMORY_NOT_FOUND", message="Không tìm thấy mục bộ nhớ.")
        if row.user_id != user_id:
            raise ForbiddenError(
                code="FORBIDDEN", message="Không có quyền xóa bộ nhớ của người khác."
            )
        await self._session.delete(row)
        await self._session.commit()

    # Usage & Quota Analytics
    async def get_my_usage(self, user_id: uuid.UUID, user_role: str) -> dict[str, Any]:
        now = datetime.now(UTC)
        day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        day_rows = (
            (
                await self._session.execute(
                    select(AIUsageLog).where(
                        AIUsageLog.user_id == user_id,
                        AIUsageLog.created_at >= day_start,
                    )
                )
            )
            .scalars()
            .all()
        )
        month_rows = (
            (
                await self._session.execute(
                    select(AIUsageLog).where(
                        AIUsageLog.user_id == user_id,
                        AIUsageLog.created_at >= month_start,
                    )
                )
            )
            .scalars()
            .all()
        )
        daily_limit = await self._resolve_user_daily_limit(user_role)
        settings = get_settings()
        return {
            "requests_today": len(day_rows),
            "daily_limit": daily_limit,
            "requests_month": len(month_rows),
            "tokens_today": sum(r.tokens_in + r.tokens_out for r in day_rows),
            "tokens_month": sum(r.tokens_in + r.tokens_out for r in month_rows),
            "estimated_cost_month_usd": round(
                sum(float(r.estimated_cost_usd) for r in month_rows), 6
            ),
            "monthly_budget_limit_usd": settings.ai_monthly_budget_limit,
            "tier": user_role,
        }

    async def get_limits_summary(self, user_role: str) -> dict[str, Any]:
        settings = get_settings()
        return {
            "tier": user_role,
            "requests_per_minute": 20,
            "daily_request_limit": await self._resolve_user_daily_limit(user_role),
            "max_output_tokens": settings.ai_max_output_tokens,
            "max_concurrent_requests": settings.ai_max_concurrent_requests,
            "max_attachment_size_mb": 4,
            "monthly_budget_limit_usd": settings.ai_monthly_budget_limit,
        }

    # Existing Phase 4 Agent & HITL Support (Preserved intact)
    async def invoke_agent(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        agent_name: str,
        payload: AgentInvokeRequest,
    ) -> AgentInvokeOut:
        await self._ensure_ai_available(user_id, user_role)
        allow_memory = await self._users_facade.get_ai_memory_allowed(user_id)

        sanitized_goal = scrub_pii(payload.goal.strip())
        if detect_prompt_injection(sanitized_goal):
            raise ValidationAppError(
                code="PROMPT_INJECTION_BLOCKED",
                message="Yêu cầu chứa mẫu thao túng hệ thống và đã bị từ chối.",
            )

        if payload.thread_id is not None:
            thread = await self._get_owned_thread(user_id, payload.thread_id)
        else:
            agent_upper = agent_name.upper().strip()
            valid_agent = agent_upper if agent_name.lower().strip() in AGENT_SPECS else "CONTENT"
            thread = AIThread(
                id=generate_uuid7(),
                user_id=user_id,
                agent_type=valid_agent,
                title=f"Agent {agent_name.lower()}: {sanitized_goal[:40]}",
                memory_enabled=allow_memory,
            )
            self._session.add(thread)
            await self._session.flush()

        exec_result = await execute_agent(
            session=self._session,
            agent_name=agent_name,
            user_id=user_id,
            user_role=user_role,
            goal=sanitized_goal,
            context=payload.context,
            propose_action=payload.propose_action,
        )

        pending_out: list[AIPendingActionOut] = []
        if exec_result.proposed_action is not None:
            pending = AIPendingAction(
                id=generate_uuid7(),
                user_id=user_id,
                thread_id=thread.id,
                agent_name=agent_name.lower().strip(),
                action_type=exec_result.proposed_action.action_type,
                payload_json=exec_result.proposed_action.payload_json,
                summary_text=exec_result.proposed_action.summary_text,
                status="AWAITING_CONFIRMATION",
                expires_at=datetime.now(UTC) + timedelta(minutes=_PENDING_ACTION_TTL_MINUTES),
            )
            self._session.add(pending)
            await self._session.flush()
            pending_out.append(self._to_pending_out(pending))

        self._session.add(
            AIMessage(
                id=generate_uuid7(),
                thread_id=thread.id,
                role="USER",
                content=sanitized_goal,
                provider_used="user",
                model_used="user-input",
            )
        )
        self._session.add(
            AIMessage(
                id=generate_uuid7(),
                thread_id=thread.id,
                role="ASSISTANT",
                content=exec_result.reply,
                structured_data=exec_result.structured_output,
                provider_used=exec_result.llm_result.provider,
                model_used=exec_result.llm_result.model,
                tokens_in=exec_result.llm_result.tokens_in,
                tokens_out=exec_result.llm_result.tokens_out,
            )
        )
        thread.last_message_at = datetime.now(UTC)
        await self._record_usage(
            user_id=user_id,
            agent_name=agent_name.lower().strip(),
            provider=exec_result.llm_result.provider,
            model=exec_result.llm_result.model,
            tokens_in=exec_result.llm_result.tokens_in,
            tokens_out=exec_result.llm_result.tokens_out,
            cost_usd=exec_result.llm_result.cost_usd,
        )
        await self._session.commit()

        return AgentInvokeOut(
            thread_id=thread.id,
            agent_name=agent_name.lower().strip(),
            reply=exec_result.reply,
            structured_output=exec_result.structured_output,
            pending_actions=pending_out,
            model_used=exec_result.llm_result.model,
        )

    async def list_pending_actions(self, user_id: uuid.UUID) -> list[AIPendingActionOut]:
        now = datetime.now(UTC)
        rows = (
            (
                await self._session.execute(
                    select(AIPendingAction)
                    .where(
                        AIPendingAction.user_id == user_id,
                        AIPendingAction.status == "AWAITING_CONFIRMATION",
                    )
                    .order_by(AIPendingAction.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        active: list[AIPendingActionOut] = []
        changed = False
        for row in rows:
            if _ensure_utc(row.expires_at) < now:
                row.status = "EXPIRED"
                changed = True
            else:
                active.append(self._to_pending_out(row))
        if changed:
            await self._session.commit()
        return active

    async def confirm_action(
        self,
        *,
        user_id: uuid.UUID,
        action_id: uuid.UUID,
        payload: ConfirmPendingActionRequest,
    ) -> ActionExecutionOut:
        action = (
            await self._session.execute(
                select(AIPendingAction).where(
                    AIPendingAction.id == action_id,
                    AIPendingAction.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if action is None:
            raise NotFoundError(
                code="PENDING_ACTION_NOT_FOUND", message="Không tìm thấy hành động chờ xác nhận."
            )
        if action.status != "AWAITING_CONFIRMATION":
            raise ConflictError(
                code="ACTION_ALREADY_PROCESSED",
                message=f"Hành động đã ở trạng thái '{action.status}'.",
            )
        if _ensure_utc(action.expires_at) < datetime.now(UTC):
            action.status = "EXPIRED"
            await self._session.commit()
            raise ConflictError(code="ACTION_EXPIRED", message="Hành động chờ xác nhận đã hết hạn.")

        effective = dict(action.payload_json)
        if payload.edited_payload:
            effective.update(payload.edited_payload)

        result: dict[str, Any] = {}
        if action.action_type == "PUBLISH_POST":
            media_inputs = [
                PostMediaInput(
                    media_id=uuid.UUID(str(item["media_id"])),
                    sort_order=int(item.get("sort_order", idx)),
                    alt_text=item.get("alt_text"),
                )
                for idx, item in enumerate(effective.get("media_items", []))
                if isinstance(item, dict) and item.get("media_id")
            ]
            post = await SocialFeedService(self._session).create_post(
                user_id,
                CreatePostRequest(
                    post_type=str(effective.get("post_type") or "TEXT").upper(),  # type: ignore[arg-type]
                    caption=str(effective.get("caption") or ""),
                    visibility=str(effective.get("visibility") or "PUBLIC").upper(),  # type: ignore[arg-type]
                    allow_comments=bool(effective.get("allow_comments", True)),
                    media_items=media_inputs,
                ),
            )
            result = {"post_id": str(post.id), "visibility": post.visibility}

        elif action.action_type == "SCHEDULE_POST":
            result = {
                "scheduled_for": effective.get("scheduled_for"),
                "caption": effective.get("caption", ""),
                "status": "SCHEDULED",
            }

        elif action.action_type == "DELETE_POST":
            raw_post_id = str(effective.get("post_id") or "")
            if not raw_post_id:
                raise ValidationAppError(
                    code="MISSING_POST_ID", message="Thiếu post_id để thực hiện xóa bài viết."
                )
            await SocialFeedService(self._session).delete_post(uuid.UUID(raw_post_id), user_id)
            result = {"deleted_post_id": raw_post_id}

        elif action.action_type == "SEND_MESSAGE":
            raw_conv_id = str(effective.get("conversation_id") or "")
            body = str(effective.get("body") or "").strip()
            if not raw_conv_id or not body:
                raise ValidationAppError(
                    code="INVALID_MESSAGE_ACTION",
                    message="Thiếu conversation_id hoặc nội dung tin nhắn.",
                )
            msg = await MessagingService(self._session).send_message(
                sender_id=user_id,
                conversation_id=uuid.UUID(raw_conv_id),
                payload=SendMessageRequest(
                    client_msg_id=uuid.uuid4(),
                    message_type="TEXT",
                    body=body,
                ),
            )
            result = {"message_id": str(msg.id), "conversation_id": raw_conv_id}

        elif action.action_type == "UPDATE_PRIVACY":
            updated = await UsersAuthService(self._session).update_privacy(
                user_id,
                UpdatePrivacySettingsRequest(**effective),
            )
            result = updated.model_dump(mode="json")

        else:
            raise ValidationAppError(
                code="UNSUPPORTED_ACTION",
                message=f"Không thể thực thi loại hành động '{action.action_type}'.",
            )

        action.status = "EXECUTED"
        action.confirmed_at = datetime.now(UTC)
        action.payload_json = effective
        await self._session.commit()
        return ActionExecutionOut(action_id=action.id, status="EXECUTED", result=result)

    async def reject_action(
        self, *, user_id: uuid.UUID, action_id: uuid.UUID
    ) -> ActionExecutionOut:
        action = (
            await self._session.execute(
                select(AIPendingAction).where(
                    AIPendingAction.id == action_id,
                    AIPendingAction.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if action is None:
            raise NotFoundError(
                code="PENDING_ACTION_NOT_FOUND", message="Không tìm thấy hành động chờ xác nhận."
            )
        if action.status != "AWAITING_CONFIRMATION":
            raise ConflictError(
                code="ACTION_ALREADY_PROCESSED",
                message=f"Hành động đã ở trạng thái '{action.status}'.",
            )
        action.status = "REJECTED"
        await self._session.commit()
        return ActionExecutionOut(action_id=action.id, status="REJECTED", result={})
