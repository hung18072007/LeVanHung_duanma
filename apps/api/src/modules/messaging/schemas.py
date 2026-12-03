import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class CreateConversationRequest(BaseModel):
    conv_type: Literal["DIRECT", "GROUP"]
    participant_ids: list[uuid.UUID] = Field(min_length=1, max_length=99)
    title: str | None = Field(default=None, max_length=100)
    avatar_media_id: uuid.UUID | None = None


class GroupRoleUpdate(BaseModel):
    user_id: uuid.UUID
    member_role: Literal["ADMIN", "MEMBER"]


class UpdateConversationRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=100)
    avatar_media_id: uuid.UUID | None = None
    add_member_ids: list[uuid.UUID] = Field(default_factory=list, max_length=20)
    remove_member_id: uuid.UUID | None = None
    leave: bool = False
    mute_minutes: int | None = Field(default=None, ge=0, le=525600)
    is_archived: bool | None = None
    is_pinned: bool | None = None
    transfer_owner_to_user_id: uuid.UUID | None = None
    role_update: GroupRoleUpdate | None = None


class AddConversationMembersRequest(BaseModel):
    user_ids: list[uuid.UUID] = Field(min_length=1, max_length=50)


class ConversationMemberOut(BaseModel):
    user_id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    member_role: str
    is_online: bool = False
    last_seen_at: datetime | None = None
    last_read_message_id: uuid.UUID | None = None


class MessageAttachmentOut(BaseModel):
    id: uuid.UUID
    media_id: uuid.UUID
    attachment_kind: str
    file_name: str
    mime_type: str | None = None
    size_bytes: int
    duration_ms: int | None = None
    public_url: str | None = None
    thumbnail_url: str | None = None


class MessageReplySnippetOut(BaseModel):
    id: uuid.UUID
    sender_id: uuid.UUID | None = None
    sender_username: str | None = None
    sender_display_name: str | None = None
    message_type: str
    body: str
    is_unsent: bool = False


class MessageReactionSummaryOut(BaseModel):
    emoji: str
    count: int
    reacted_by_me: bool = False
    user_ids: list[uuid.UUID] = Field(default_factory=list)


class MessageOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    sender_id: uuid.UUID | None = None
    sender_username: str | None = None
    sender_display_name: str | None = None
    sender_avatar_url: str | None = None
    message_type: str
    body: str
    status: str = "SENT"
    reply_to_message_id: uuid.UUID | None = None
    reply_to: MessageReplySnippetOut | None = None
    forwarded_from_message_id: uuid.UUID | None = None
    shared_post_id: uuid.UUID | None = None
    client_msg_id: uuid.UUID
    attachments: list[MessageAttachmentOut] = Field(default_factory=list)
    reactions: list[MessageReactionSummaryOut] = Field(default_factory=list)
    is_pinned: bool = False
    delivered_count: int = 0
    read_count: int = 0
    read_by_user_ids: list[uuid.UUID] = Field(default_factory=list)
    edited_at: datetime | None = None
    unsent_at: datetime | None = None
    created_at: datetime


class MessagePinOut(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    message_id: uuid.UUID
    pinned_by: uuid.UUID | None = None
    pinned_at: datetime
    message: MessageOut


class MessageReceiptOut(BaseModel):
    user_id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    delivered_at: datetime | None = None
    read_at: datetime | None = None
    device_id: str | None = None


class ConversationOut(BaseModel):
    id: uuid.UUID
    conv_type: str
    title: str | None = None
    avatar_media_id: uuid.UUID | None = None
    avatar_url: str | None = None
    last_message_id: uuid.UUID | None = None
    last_message_at: datetime | None = None
    last_message_preview: str | None = None
    unread_count: int = 0
    is_pinned: bool = False
    is_archived: bool = False
    muted_until: datetime | None = None
    pinned_messages_count: int = 0
    members: list[ConversationMemberOut]


class SendMessageRequest(BaseModel):
    client_msg_id: uuid.UUID
    message_type: Literal["TEXT", "MEDIA", "FILE", "VOICE", "POST_SHARE"] = "TEXT"
    body: str = Field(default="", max_length=4000)
    attachment_media_ids: list[uuid.UUID] = Field(default_factory=list, max_length=10)
    reply_to_message_id: uuid.UUID | None = None
    forwarded_from_message_id: uuid.UUID | None = None
    shared_post_id: uuid.UUID | None = None


class EditMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


class MessageReactionRequest(BaseModel):
    emoji: str = Field(min_length=1, max_length=32)


class MarkConversationReadRequest(BaseModel):
    message_id: uuid.UUID
    device_id: str | None = Field(default=None, max_length=80)


class MarkMessageReadRequest(BaseModel):
    device_id: str | None = Field(default=None, max_length=80)


class MarkDeliveredRequest(BaseModel):
    message_ids: list[uuid.UUID] = Field(default_factory=list, max_length=100)
    device_id: str | None = Field(default=None, max_length=80)


class ReportMessageRequest(BaseModel):
    reason_code: Literal[
        "SPAM",
        "HARASSMENT",
        "BULLYING",
        "HATE_SPEECH",
        "NSFW",
        "SEXUAL_EXPLOITATION",
        "CHILD_SAFETY",
        "VIOLENCE",
        "THREATS",
        "SCAM",
        "FRAUD",
        "IMPERSONATION",
        "COPYRIGHT",
        "MISINFORMATION",
        "SELF_HARM",
        "ILLEGAL_CONTENT",
        "OTHER",
    ]
    description: str | None = Field(default=None, max_length=1500)
