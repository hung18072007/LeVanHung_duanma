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


class AIThreadOut(BaseModel):
    id: uuid.UUID
    agent_type: str
    title: str
    memory_enabled: bool
    last_message_at: datetime


class AIMessageOut(BaseModel):
    id: uuid.UUID
    role: str
    content: str
    structured_data: dict[str, Any] = Field(default_factory=dict)
    model_used: str
    tokens_in: int
    tokens_out: int
    created_at: datetime


class AIChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    stream: bool = False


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
