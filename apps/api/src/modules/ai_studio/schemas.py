import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class CreateAIThreadRequest(BaseModel):
    agent_type: Literal[
        "CHATBOT",
        "CONTENT",
        "VIDEO",
        "CAPTION",
        "HASHTAG",
        "CREATOR",
        "ANALYTICS",
        "SUPPORT",
        "MODERATION",
    ] = "CHATBOT"
    title: str = Field(default="Hội thoại mới", min_length=1, max_length=120)
    context_post_id: uuid.UUID | None = None
    model: str | None = Field(default=None, max_length=80)


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    status: Literal["ACTIVE", "ARCHIVED"] | None = None
    is_pinned: bool | None = None
    model: str | None = Field(default=None, max_length=80)
    memory_enabled: bool | None = None


class AIThreadOut(BaseModel):
    id: uuid.UUID
    agent_type: str
    title: str
    provider: str = "vyro_local"
    model: str = "vyro-assistant-v1"
    status: str = "ACTIVE"
    is_pinned: bool = False
    summary_text: str | None = None
    memory_enabled: bool
    last_message_at: datetime
    created_at: datetime | None = None


class AIMessageAttachmentIn(BaseModel):
    media_id: uuid.UUID | None = None
    kind: Literal["IMAGE", "VIDEO", "DOCUMENT"] = "IMAGE"
    name: str = Field(default="attachment", max_length=255)
    text_excerpt: str | None = Field(default=None, max_length=8000)


class AIMessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    content_type: str = "text"
    attachments: list[dict[str, Any]] = Field(default_factory=list)
    structured_data: dict[str, Any] = Field(default_factory=dict)
    provider_used: str = "vyro_local"
    model_used: str
    tokens_in: int
    tokens_out: int
    created_at: datetime


class AIChatRequest(BaseModel):
    conversation_id: uuid.UUID | None = None
    message: str = Field(min_length=1, max_length=6000)
    model: str | None = Field(default=None, max_length=80)
    stream: bool = False
    use_rag: bool = True
    attachments: list[AIMessageAttachmentIn] = Field(default_factory=list, max_length=4)


class EditMessageRequest(BaseModel):
    content: str = Field(min_length=1, max_length=6000)
    regenerate: bool = True


class IngestKnowledgeDocRequest(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    content: str = Field(min_length=10, max_length=40000)
    visibility: Literal["PUBLIC", "USER_PRIVATE", "ADMIN"] = "USER_PRIVATE"
    source_type: Literal["TEXT", "MARKDOWN", "TXT", "PDF", "DOCX"] = "TEXT"
    media_id: uuid.UUID | None = None


class KnowledgeDocOut(BaseModel):
    id: uuid.UUID
    title: str
    visibility: str
    source_type: str
    status: str
    chunk_count: int = 0
    created_at: datetime


class UpsertMemoryRequest(BaseModel):
    memory_key: str = Field(min_length=1, max_length=80)
    memory_value: str = Field(min_length=1, max_length=500)
    category: Literal["preference", "style", "audience", "goal"] = "preference"
    consented: bool = True


class UserMemoryOut(BaseModel):
    id: uuid.UUID
    memory_key: str
    memory_value: str
    category: str
    consented: bool
    updated_at: datetime


class CreatorIdeasRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    platform: Literal["tiktok", "instagram_reels", "youtube_shorts", "facebook_reels"] = "tiktok"
    count: int = Field(default=5, ge=1, le=10)
    model: str | None = None


class CreatorScriptRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    industry: str = Field(default="Sáng tạo nội dung", max_length=120)
    audience: str = Field(default="Giới trẻ 18–30", max_length=120)
    duration_sec: int = Field(default=45, ge=15, le=180)
    style: str = Field(default="Năng động", max_length=80)
    goal: str = Field(default="Tăng tương tác", max_length=120)
    language: str = Field(default="vi", max_length=20)
    model: str | None = None


class CreatorCaptionsRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=800)
    caption_type: Literal[
        "short", "long", "storytelling", "promotional", "educational", "funny", "emotional"
    ] = "short"
    tone: Literal["friendly", "professional", "funny", "inspirational", "minimal", "persuasive"] = (
        "friendly"
    )
    model: str | None = None


class CreatorHashtagsRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    industry: str = Field(default="General", max_length=100)
    audience: str = Field(default="Cộng đồng VYRO", max_length=100)
    platform: str = Field(default="tiktok", max_length=40)
    model: str | None = None


class CreatorCalendarRequest(BaseModel):
    topic: str = Field(min_length=2, max_length=500)
    platform: str = Field(default="tiktok", max_length=40)
    days: Literal[7, 14, 30] = 7
    save_to_db: bool = True
    title: str | None = Field(default=None, max_length=150)
    model: str | None = None


class CreatorRewriteRequest(BaseModel):
    content: str = Field(min_length=2, max_length=4000)
    mode: Literal[
        "rewrite", "shorten", "expand", "tone", "translate", "grammar", "optimize_title", "variants"
    ] = "rewrite"
    target_tone: str = Field(default="Chuyên nghiệp", max_length=80)
    target_language: str = Field(default="en", max_length=30)
    model: str | None = None


class CreatorVideoPlanRequest(BaseModel):
    concept: str = Field(min_length=2, max_length=1000)
    duration_sec: int = Field(default=30, ge=10, le=180)
    model: str | None = None


class AIPendingActionOut(BaseModel):
    action_id: uuid.UUID
    agent_name: str
    action_type: str
    summary_text: str
    payload_json: dict[str, Any]
    status: str
    expires_at: datetime


class AgentInvokeRequest(BaseModel):
    thread_id: uuid.UUID | None = None
    goal: str = Field(min_length=1, max_length=4000)
    context: dict[str, Any] = Field(default_factory=dict)
    propose_action: Literal[
        "NONE", "PUBLISH_POST", "DELETE_POST", "SCHEDULE_POST", "SEND_MESSAGE", "UPDATE_PRIVACY"
    ] = "NONE"


class AgentInvokeOut(BaseModel):
    thread_id: uuid.UUID
    agent_name: str
    reply: str
    structured_output: dict[str, Any] = Field(default_factory=dict)
    pending_actions: list[AIPendingActionOut] = Field(default_factory=list)
    model_used: str


class ConfirmPendingActionRequest(BaseModel):
    edited_payload: dict[str, Any] | None = None


class ActionExecutionOut(BaseModel):
    action_id: uuid.UUID
    status: str
    result: dict[str, Any] = Field(default_factory=dict)
