import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    conv_type: Literal["DIRECT", "GROUP"]
    participant_ids: list[uuid.UUID] = Field(min_length=1, max_length=99)
    title: str | None = Field(default=None, max_length=100)


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    add_member_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    remove_member_id: uuid.UUID | None = None
    leave: bool = False
    mute_minutes: int | None = Field(default=None, ge=0, le=525600)


class ConversationMemberOut(BaseModel):
    user_id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    member_role: str
    is_online: bool = False
    last_read_message_id: uuid.UUID | None = None


class MessageAttachmentOut(BaseModel):
    id: uuid.UUID
    media_id: uuid.UUID
    attachment_kind: str
    file_name: str
    size_bytes: int
    public_url: str | None = None
    thumbnail_url: str | None = None


class MessageOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID | None = None
    sender_username: str | None = None
    sender_display_name: str | None = None
    message_type: str
    body: str
    reply_to_message_id: uuid.UUID | None = None
    shared_post_id: uuid.UUID | None = None
    client_msg_id: uuid.UUID
    attachments: list[MessageAttachmentOut] = Field(default_factory=list)
    created_at: datetime


class ConversationOut(BaseModel):
    id: uuid.UUID
    conv_type: str
    title: str | None = None
    last_message_id: uuid.UUID | None = None
    last_message_at: datetime | None = None
    last_message_preview: str | None = None
    unread_count: int = 0
    members: list[ConversationMemberOut]


class SendMessageRequest(BaseModel):
    client_msg_id: uuid.UUID
    message_type: Literal["TEXT", "MEDIA", "FILE", "POST_SHARE"] = "TEXT"
    body: str = Field(default="", max_length=4000)
    attachment_media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    reply_to_message_id: uuid.UUID | None = None
    shared_post_id: uuid.UUID | None = None


class MarkConversationReadRequest(BaseModel):
    message_id: uuid.UUID


class ReportMessageRequest(BaseModel):
    reason_code: Literal["SPAM", "HARASSMENT", "NSFW", "VIOLENCE", "SCAM"]
    description: str | None = Field(default=None, max_length=1000)
