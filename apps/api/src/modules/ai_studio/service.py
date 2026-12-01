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
    NotFoundError,
    RateLimitedError,
    ValidationAppError,
)
from core_shared.models import SystemConfig
from modules.ai_studio.agents import AGENT_SPECS, execute_agent
from modules.ai_studio.guardrails import detect_prompt_injection, scrub_pii
from modules.ai_studio.llm_gateway import llm_gateway
from modules.ai_studio.models import AIMessage, AIPendingAction, AIThread, AIUsageLog
from modules.ai_studio.rag import retrieve_knowledge_chunks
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
from modules.messaging.schemas import SendMessageRequest
from modules.messaging.service import MessagingService
from modules.social_feed.schemas import CreatePostRequest, PostMediaInput
from modules.social_feed.service import SocialFeedService
from modules.users_auth.facade import UsersFacade
from modules.users_auth.schemas import UpdatePrivacySettingsRequest
from modules.users_auth.service import UsersAuthService

_PENDING_ACTION_TTL_MINUTES = 10


def _ensure_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt


class AIStudioService:
    """Điều phối Chatbot RAG, 8 AI Agent chuyên biệt, Guardrails và cổng HITL."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users_facade = UsersFacade(session)

    async def _ensure_ai_available(self, user_id: uuid.UUID) -> None:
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

        settings = get_settings()
        limit = settings.ai_daily_request_limit
        limit_row = (
            await self._session.execute(
                select(SystemConfig).where(SystemConfig.config_key == "ai.daily_request_limit")
            )
        ).scalar_one_or_none()
        if limit_row is not None and isinstance(limit_row.config_value_json.get("limit"), int):
            limit = int(limit_row.config_value_json["limit"])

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
                    AIThread.user_id == user_id,
                    AIThread.deleted_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if thread is None:
            raise NotFoundError(code="AI_THREAD_NOT_FOUND", message="Không tìm thấy hội thoại AI.")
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
    ) -> None:
        self._session.add(
            AIUsageLog(
                id=generate_uuid7(),
                user_id=user_id,
                agent_name=agent_name,
                provider=provider,
                model=model,
                tokens_in=tokens_in,
                tokens_out=tokens_out,
                estimated_cost_usd=cost_usd,
            )
        )

    @staticmethod
    def _to_thread_out(thread: AIThread) -> AIThreadOut:
        return AIThreadOut(
            id=thread.id,
            agent_type=thread.agent_type,
            title=thread.title,
            memory_enabled=thread.memory_enabled,
            last_message_at=thread.last_message_at,
        )

    @staticmethod
    def _to_message_out(msg: AIMessage) -> AIMessageOut:
        return AIMessageOut(
            id=msg.id,
            role=msg.role,
            content=msg.content,
            structured_data=msg.structured_data,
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
        allow_memory = await self._users_facade.get_ai_memory_allowed(user_id)
        thread = AIThread(
            id=generate_uuid7(),
            user_id=user_id,
            agent_type=payload.agent_type,
            title=payload.title.strip(),
            context_post_id=payload.context_post_id,
            memory_enabled=allow_memory,
        )
        self._session.add(thread)
        await self._session.commit()
        return self._to_thread_out(thread)

    async def list_threads(self, user_id: uuid.UUID) -> list[AIThreadOut]:
        rows = (
            (
                await self._session.execute(
                    select(AIThread)
                    .where(AIThread.user_id == user_id, AIThread.deleted_at.is_(None))
                    .order_by(AIThread.last_message_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_thread_out(row) for row in rows]

    async def delete_thread(self, user_id: uuid.UUID, thread_id: uuid.UUID) -> None:
        thread = await self._get_owned_thread(user_id, thread_id)
        thread.deleted_at = datetime.now(UTC)
        await self._session.commit()

    async def list_messages(self, user_id: uuid.UUID, thread_id: uuid.UUID) -> list[AIMessageOut]:
        await self._get_owned_thread(user_id, thread_id)
        rows = (
            (
                await self._session.execute(
                    select(AIMessage)
                    .where(AIMessage.thread_id == thread_id)
                    .order_by(AIMessage.created_at.asc())
                    .limit(200)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_message_out(row) for row in rows]

    async def chat_in_thread(
        self,
        *,
        user_id: uuid.UUID,
        thread_id: uuid.UUID,
        payload: AIChatRequest,
    ) -> AIMessageOut:
        await self._ensure_ai_available(user_id)
        thread = await self._get_owned_thread(user_id, thread_id)
        allow_memory = await self._users_facade.get_ai_memory_allowed(user_id)
        thread.memory_enabled = allow_memory

        sanitized_message = scrub_pii(payload.message.strip())
        injection_detected = detect_prompt_injection(sanitized_message)

        user_msg = AIMessage(
            id=generate_uuid7(),
            thread_id=thread.id,
            role="USER",
            content=sanitized_message,
            structured_data={"pii_scrubbed": sanitized_message != payload.message.strip()},
            model_used="user-input",
        )
        self._session.add(user_msg)

        if injection_detected:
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
                model_used="vyro-guardrail",
                tokens_in=len(sanitized_message.split()),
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
            )
            await self._session.commit()
            return self._to_message_out(assistant_msg)

        history: list[tuple[str, str]] = []
        if allow_memory:
            recent = (
                (
                    await self._session.execute(
                        select(AIMessage)
                        .where(AIMessage.thread_id == thread.id)
                        .order_by(AIMessage.created_at.desc())
                        .limit(8)
                    )
                )
                .scalars()
                .all()
            )
            history = [(m.role, m.content) for m in reversed(recent)]

        chunks = await retrieve_knowledge_chunks(self._session, sanitized_message, limit=2)
        if chunks:
            rag_context = "\n\n".join(f"[{title}]\n{chunk}" for title, chunk in chunks)
            fallback = f"Dựa trên tài liệu chính thức của VYRO:\n\n{rag_context}"
        else:
            rag_context = ""
            fallback = (
                f'Mình đã ghi nhận câu hỏi của bạn: "{sanitized_message}". '
                "Hãy hỏi về tải lên, Creative Studio, quyền riêng tư hoặc chuyển sang AI Studio."
            )

        llm_res = await llm_gateway.generate(
            system_prompt=(
                "Bạn là Trợ lý AI của mạng xã hội VYRO. Chỉ trả lời dựa trên ngữ cảnh VYRO hợp lệ, "
                "không bao giờ tiết lộ bí mật hệ thống hay dữ liệu của người dùng khác.\n"
                + (f"Ngữ cảnh RAG:\n{rag_context}" if rag_context else "")
            ),
            user_prompt=sanitized_message,
            history=history,
            fallback_text=fallback,
        )

        assistant_msg = AIMessage(
            id=generate_uuid7(),
            thread_id=thread.id,
            role="ASSISTANT",
            content=llm_res.text,
            structured_data={
                "memory_used": allow_memory,
                "rag_sources": [title for title, _ in chunks],
            },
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
        )
        await self._session.commit()
        return self._to_message_out(assistant_msg)

    async def stream_chat_events(
        self,
        *,
        user_id: uuid.UUID,
        thread_id: uuid.UUID,
        payload: AIChatRequest,
    ) -> AsyncGenerator[dict[str, Any], None]:
        msg = await self.chat_in_thread(user_id=user_id, thread_id=thread_id, payload=payload)
        words = msg.content.split(" ")
        for idx, word in enumerate(words):
            piece = word if idx == len(words) - 1 else f"{word} "
            yield {"event": "delta", "data": {"delta": piece}}
        yield {
            "event": "done",
            "data": {"message": msg.model_dump(mode="json")},
        }

    async def invoke_agent(
        self,
        *,
        user_id: uuid.UUID,
        user_role: str,
        agent_name: str,
        payload: AgentInvokeRequest,
    ) -> AgentInvokeOut:
        await self._ensure_ai_available(user_id)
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
