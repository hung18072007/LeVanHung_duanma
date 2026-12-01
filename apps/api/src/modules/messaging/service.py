import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from core_shared.ws_manager import ws_manager
from modules.media_pipeline.facade import MediaFacade
from modules.messaging.models import Conversation, ConversationMember, Message, MessageAttachment
from modules.messaging.schemas import (
    ConversationMemberOut,
    ConversationOut,
    CreateConversationRequest,
    MessageAttachmentOut,
    MessageOut,
    SendMessageRequest,
    UpdateConversationRequest,
)
from modules.users_auth.facade import UsersFacade


class MessagingService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)
        self._media = MediaFacade(session)

    async def _require_active_member(
        self, conversation_id: uuid.UUID, user_id: uuid.UUID
    ) -> ConversationMember:
        member = (
            await self._session.execute(
                select(ConversationMember).where(
                    ConversationMember.conversation_id == conversation_id,
                    ConversationMember.user_id == user_id,
                    ConversationMember.left_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if member is None:
            raise ForbiddenError(
                code="NOT_CONVERSATION_MEMBER",
                message="Bạn không phải thành viên của cuộc trò chuyện này.",
            )
        return member

    async def _hydrate_conversation(
        self, conv: Conversation, viewer_id: uuid.UUID
    ) -> ConversationOut:
        member_rows = (
            (
                await self._session.execute(
                    select(ConversationMember).where(
                        ConversationMember.conversation_id == conv.id,
                        ConversationMember.left_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        user_ids = [m.user_id for m in member_rows]
        authors = await self._users.get_author_summaries(user_ids)
        show_online_map = await self._users.get_show_online_map(user_ids)

        members_out: list[ConversationMemberOut] = []
        viewer_member: ConversationMember | None = None
        for m in member_rows:
            if m.user_id == viewer_id:
                viewer_member = m
            a = authors.get(m.user_id)
            if a is None:
                continue
            can_show = show_online_map.get(m.user_id, True)
            online = await ws_manager.is_online(m.user_id) if can_show else False
            members_out.append(
                ConversationMemberOut(
                    user_id=m.user_id,
                    username=a.username,
                    display_name=a.display_name,
                    avatar_url=a.avatar_url,
                    member_role=m.member_role,
                    is_online=online,
                    last_read_message_id=m.last_read_message_id,
                )
            )

        last_preview: str | None = None
        if conv.last_message_id is not None:
            last_msg = (
                await self._session.execute(
                    select(Message).where(Message.id == conv.last_message_id)
                )
            ).scalar_one_or_none()
            if last_msg is not None:
                last_preview = last_msg.body or f"[{last_msg.message_type}]"

        unread_count = 0
        if viewer_member is not None:
            q = select(func.count(Message.id)).where(
                Message.conversation_id == conv.id,
                Message.deleted_at.is_(None),
                Message.sender_id != viewer_id,
            )
            if viewer_member.last_read_at is not None:
                q = q.where(Message.created_at > viewer_member.last_read_at)
            unread_count = int((await self._session.execute(q)).scalar_one())

        return ConversationOut(
            id=conv.id,
            conv_type=conv.conv_type,
            title=conv.title,
            last_message_id=conv.last_message_id,
            last_message_at=conv.last_message_at,
            last_message_preview=last_preview,
            unread_count=unread_count,
            members=members_out,
        )

    async def create_or_get_conversation(
        self, creator_id: uuid.UUID, payload: CreateConversationRequest
    ) -> ConversationOut:
        others = [uid for uid in dict.fromkeys(payload.participant_ids) if uid != creator_id]
        if not others:
            raise ValidationAppError(
                code="INVALID_PARTICIPANTS", message="Cần ít nhất 1 người nhận khác."
            )

        for target_id in others:
            if not await self._users.can_message_user(creator_id, target_id):
                raise ForbiddenError(
                    code="MESSAGING_PRIVACY_RESTRICTED",
                    message="Không thể nhắn tin do cài đặt quyền riêng tư hoặc chặn.",
                )

        if payload.conv_type == "DIRECT":
            if len(others) != 1:
                raise ValidationAppError(
                    code="DIRECT_REQUIRES_ONE", message="Chat 1-1 chỉ gồm 2 người."
                )
            pair = sorted([str(creator_id), str(others[0])])
            pair_key = f"{pair[0]}:{pair[1]}"
            existing = (
                await self._session.execute(
                    select(Conversation).where(Conversation.direct_pair_key == pair_key)
                )
            ).scalar_one_or_none()
            if existing is not None:
                return await self._hydrate_conversation(existing, creator_id)

            conv = Conversation(
                id=generate_uuid7(),
                conv_type="DIRECT",
                direct_pair_key=pair_key,
                created_by=creator_id,
            )
            self._session.add(conv)
            self._session.add(
                ConversationMember(conversation_id=conv.id, user_id=creator_id, member_role="OWNER")
            )
            self._session.add(
                ConversationMember(conversation_id=conv.id, user_id=others[0], member_role="MEMBER")
            )
            await self._session.commit()
            return await self._hydrate_conversation(conv, creator_id)

        # GROUP
        if len(others) + 1 > 100:
            raise ValidationAppError(
                code="GROUP_SIZE_EXCEEDED", message="Nhóm chat tối đa 100 thành viên."
            )
        conv = Conversation(
            id=generate_uuid7(),
            conv_type="GROUP",
            title=(payload.title or "Nhóm chat mới").strip(),
            created_by=creator_id,
        )
        self._session.add(conv)
        self._session.add(
            ConversationMember(conversation_id=conv.id, user_id=creator_id, member_role="OWNER")
        )
        for uid in others:
            self._session.add(
                ConversationMember(conversation_id=conv.id, user_id=uid, member_role="MEMBER")
            )
        await self._session.commit()
        return await self._hydrate_conversation(conv, creator_id)

    async def list_conversations(self, user_id: uuid.UUID) -> list[ConversationOut]:
        rows = (
            (
                await self._session.execute(
                    select(Conversation)
                    .join(ConversationMember, Conversation.id == ConversationMember.conversation_id)
                    .where(
                        ConversationMember.user_id == user_id,
                        ConversationMember.left_at.is_(None),
                    )
                    .order_by(Conversation.last_message_at.desc(), Conversation.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [await self._hydrate_conversation(c, user_id) for c in rows]

    async def update_conversation(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        payload: UpdateConversationRequest,
    ) -> ConversationOut:
        member = await self._require_active_member(conversation_id, user_id)
        conv = (
            await self._session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
        ).scalar_one()

        if payload.mute_minutes is not None:
            member.muted_until = (
                datetime.now(UTC) + timedelta(minutes=payload.mute_minutes)
                if payload.mute_minutes > 0
                else None
            )

        if payload.leave and conv.conv_type == "GROUP":
            member.left_at = datetime.now(UTC)

        if conv.conv_type == "GROUP" and member.member_role in ("OWNER", "ADMIN"):
            if payload.title is not None:
                conv.title = payload.title.strip()
            for uid in payload.add_member_ids:
                if await self._users.can_message_user(user_id, uid):
                    existing_m = (
                        await self._session.execute(
                            select(ConversationMember).where(
                                ConversationMember.conversation_id == conv.id,
                                ConversationMember.user_id == uid,
                            )
                        )
                    ).scalar_one_or_none()
                    if existing_m is None:
                        self._session.add(
                            ConversationMember(
                                conversation_id=conv.id, user_id=uid, member_role="MEMBER"
                            )
                        )
                    elif existing_m.left_at is not None:
                        existing_m.left_at = None
            if payload.remove_member_id and payload.remove_member_id != user_id:
                rem = (
                    await self._session.execute(
                        select(ConversationMember).where(
                            ConversationMember.conversation_id == conv.id,
                            ConversationMember.user_id == payload.remove_member_id,
                        )
                    )
                ).scalar_one_or_none()
                if rem is not None:
                    rem.left_at = datetime.now(UTC)

        await self._session.commit()
        return await self._hydrate_conversation(conv, user_id)

    async def _hydrate_messages(self, msgs: list[Message]) -> list[MessageOut]:
        if not msgs:
            return []
        sender_ids = [m.sender_id for m in msgs if m.sender_id is not None]
        authors = await self._users.get_author_summaries(sender_ids)
        msg_ids = [m.id for m in msgs]

        att_rows = (
            (
                await self._session.execute(
                    select(MessageAttachment).where(MessageAttachment.message_id.in_(msg_ids))
                )
            )
            .scalars()
            .all()
        )
        media_map = await self._media.get_media_map([a.media_id for a in att_rows])
        att_by_msg: dict[uuid.UUID, list[MessageAttachmentOut]] = {}
        for a in att_rows:
            ms = media_map.get(a.media_id)
            att_by_msg.setdefault(a.message_id, []).append(
                MessageAttachmentOut(
                    id=a.id,
                    media_id=a.media_id,
                    attachment_kind=a.attachment_kind,
                    file_name=a.file_name,
                    size_bytes=a.size_bytes,
                    public_url=ms.public_url if ms else None,
                    thumbnail_url=ms.thumbnail_url if ms else None,
                )
            )

        out: list[MessageOut] = []
        for m in msgs:
            author = authors.get(m.sender_id) if m.sender_id else None
            out.append(
                MessageOut(
                    id=m.id,
                    conversation_id=m.conversation_id,
                    sender_id=m.sender_id,
                    sender_username=author.username if author else None,
                    sender_display_name=author.display_name if author else None,
                    message_type=m.message_type,
                    body=m.body,
                    reply_to_message_id=m.reply_to_message_id,
                    shared_post_id=m.shared_post_id,
                    client_msg_id=m.client_msg_id,
                    attachments=att_by_msg.get(m.id, []),
                    created_at=m.created_at,
                )
            )
        return out

    async def list_messages(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, limit: int = 50
    ) -> list[MessageOut]:
        await self._require_active_member(conversation_id, user_id)
        rows = list(
            (
                await self._session.execute(
                    select(Message)
                    .where(Message.conversation_id == conversation_id, Message.deleted_at.is_(None))
                    .order_by(Message.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        rows.reverse()
        return await self._hydrate_messages(rows)

    async def send_message(
        self,
        *,
        sender_id: uuid.UUID,
        conversation_id: uuid.UUID,
        payload: SendMessageRequest,
    ) -> MessageOut:
        await self._require_active_member(conversation_id, sender_id)
        conv = (
            await self._session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
        ).scalar_one()

        # Idempotency check (mạng chập chờn không tạo trùng tin)
        existing = (
            await self._session.execute(
                select(Message).where(
                    Message.sender_id == sender_id,
                    Message.client_msg_id == payload.client_msg_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return (await self._hydrate_messages([existing]))[0]

        active_members = (
            (
                await self._session.execute(
                    select(ConversationMember).where(
                        ConversationMember.conversation_id == conv.id,
                        ConversationMember.left_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )

        if conv.conv_type == "DIRECT":
            other_ids = [m.user_id for m in active_members if m.user_id != sender_id]
            for oid in other_ids:
                if await self._users.is_blocked_pair(sender_id, oid):
                    raise ForbiddenError(
                        code="USER_BLOCKED", message="Không thể gửi tin nhắn do có quan hệ chặn."
                    )

        if payload.message_type == "TEXT" and not payload.body.strip():
            raise ValidationAppError(code="EMPTY_MESSAGE", message="Tin nhắn không được để trống.")

        media_summaries = {}
        if payload.attachment_media_ids:
            media_summaries = await self._media.verify_owned_media_ids(
                owner_id=sender_id, media_ids=payload.attachment_media_ids
            )
            for mid, ms in media_summaries.items():
                if ms.status != "READY":
                    raise ValidationAppError(
                        code="MEDIA_NOT_READY",
                        message=f"Tệp đính kèm {mid} chưa xử lý xong.",
                    )

        now = datetime.now(UTC)
        msg = Message(
            id=generate_uuid7(),
            conversation_id=conv.id,
            sender_id=sender_id,
            message_type=payload.message_type,
            body=payload.body.strip(),
            reply_to_message_id=payload.reply_to_message_id,
            shared_post_id=payload.shared_post_id,
            client_msg_id=payload.client_msg_id,
            created_at=now,
        )
        self._session.add(msg)
        await self._session.flush()

        for mid in payload.attachment_media_ids:
            ms = media_summaries[mid]
            kind = (
                "IMAGE"
                if ms.media_kind == "IMAGE"
                else "VIDEO"
                if ms.media_kind == "VIDEO"
                else "FILE"
            )
            self._session.add(
                MessageAttachment(
                    id=generate_uuid7(),
                    message_id=msg.id,
                    media_id=mid,
                    attachment_kind=kind,
                    file_name=f"{kind.lower()}_{mid}",
                    size_bytes=0,
                )
            )

        conv.last_message_id = msg.id
        conv.last_message_at = now
        await self._session.commit()

        hydrated = (await self._hydrate_messages([msg]))[0]
        msg_payload = hydrated.model_dump(mode="json")

        for m in active_members:
            await ws_manager.send_to_user(m.user_id, "message.new", msg_payload)

        await event_bus.publish(
            DomainEvent(
                event_name="message.sent",
                payload={"conversation_id": str(conv.id), "message_id": str(msg.id)},
            )
        )
        return hydrated

    async def mark_read(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
    ) -> None:
        member = await self._require_active_member(conversation_id, user_id)
        msg = (
            await self._session.execute(
                select(Message).where(
                    Message.id == message_id, Message.conversation_id == conversation_id
                )
            )
        ).scalar_one_or_none()
        if msg is None:
            raise NotFoundError(code="MESSAGE_NOT_FOUND", message="Không tìm thấy tin nhắn.")

        now = datetime.now(UTC)
        member.last_read_message_id = msg.id
        member.last_read_at = now
        await self._session.commit()

        active_members = (
            (
                await self._session.execute(
                    select(ConversationMember.user_id).where(
                        ConversationMember.conversation_id == conversation_id,
                        ConversationMember.left_at.is_(None),
                        ConversationMember.user_id != user_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        for uid in active_members:
            await ws_manager.send_to_user(
                uid,
                "message.read_receipt",
                {
                    "conversation_id": str(conversation_id),
                    "user_id": str(user_id),
                    "message_id": str(message_id),
                    "read_at": now.isoformat(),
                },
            )
