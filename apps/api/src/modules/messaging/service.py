import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from core_shared.rate_limit import rate_limiter
from core_shared.ws_manager import ws_manager
from modules.media_pipeline.facade import MediaFacade
from modules.messaging.models import (
    Conversation,
    ConversationMember,
    Message,
    MessageAttachment,
    MessageEdit,
    MessagePin,
    MessageReaction,
    MessageReadReceipt,
    UserPresence,
)
from modules.messaging.schemas import (
    ConversationMemberOut,
    ConversationOut,
    CreateConversationRequest,
    MessageAttachmentOut,
    MessageOut,
    MessagePinOut,
    MessageReactionSummaryOut,
    MessageReceiptOut,
    MessageReplySnippetOut,
    SendMessageRequest,
    UpdateConversationRequest,
)
from modules.trust_safety.policies import has_active_enforcement
from modules.users_auth.facade import UsersFacade

_CTRL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _sanitize_text(raw: str) -> str:
    return _CTRL_CHARS_RE.sub("", raw).strip()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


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

    async def _get_active_member_ids(self, conversation_id: uuid.UUID) -> list[uuid.UUID]:
        return list(
            (
                await self._session.execute(
                    select(ConversationMember.user_id).where(
                        ConversationMember.conversation_id == conversation_id,
                        ConversationMember.left_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )

    async def _get_message_or_404(self, message_id: uuid.UUID) -> Message:
        msg = (
            await self._session.execute(
                select(Message).where(Message.id == message_id, Message.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if msg is None:
            raise NotFoundError(code="MESSAGE_NOT_FOUND", message="Không tìm thấy tin nhắn.")
        return msg

    @staticmethod
    def _preview_for_message(msg: Message) -> str:
        if msg.unsent_at is not None:
            return "Tin nhắn đã được thu hồi"
        if msg.body:
            return msg.body[:120]
        if msg.message_type == "VOICE":
            return "[Tin nhắn thoại]"
        return f"[{msg.message_type}]"

    async def _hydrate_conversations(
        self, convs: list[Conversation], viewer_id: uuid.UUID
    ) -> list[ConversationOut]:
        if not convs:
            return []
        conv_ids = [c.id for c in convs]

        all_member_rows = (
            (
                await self._session.execute(
                    select(ConversationMember).where(
                        ConversationMember.conversation_id.in_(conv_ids),
                        ConversationMember.left_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        all_user_ids = list({m.user_id for m in all_member_rows})
        authors = await self._users.get_author_summaries(all_user_ids)
        show_online_map = await self._users.get_show_online_map(all_user_ids)

        presence_rows = (
            (
                await self._session.execute(
                    select(UserPresence).where(UserPresence.user_id.in_(all_user_ids))
                )
            )
            .scalars()
            .all()
            if all_user_ids
            else []
        )
        presence_map = {p.user_id: p for p in presence_rows}

        online_map: dict[uuid.UUID, bool] = {}
        for uid in all_user_ids:
            if show_online_map.get(uid, True):
                online_map[uid] = await ws_manager.is_online(uid)
            else:
                online_map[uid] = False

        avatar_ids = [c.avatar_media_id for c in convs if c.avatar_media_id is not None]
        avatar_media_map = await self._media.get_media_map(avatar_ids)

        last_msg_ids = [c.last_message_id for c in convs if c.last_message_id is not None]
        last_msgs_by_id: dict[uuid.UUID, Message] = {}
        if last_msg_ids:
            last_rows = (
                (await self._session.execute(select(Message).where(Message.id.in_(last_msg_ids))))
                .scalars()
                .all()
            )
            last_msgs_by_id = {m.id: m for m in last_rows}

        pin_counts_rows = (
            await self._session.execute(
                select(MessagePin.conversation_id, func.count(MessagePin.id))
                .where(MessagePin.conversation_id.in_(conv_ids))
                .group_by(MessagePin.conversation_id)
            )
        ).all()
        pin_counts = {cid: int(cnt) for cid, cnt in pin_counts_rows}

        members_by_conv: dict[uuid.UUID, list[ConversationMember]] = {}
        for m in all_member_rows:
            members_by_conv.setdefault(m.conversation_id, []).append(m)

        # Unread calculation batched per conversation using candidate recent unread messages
        viewer_members = {m.conversation_id: m for m in all_member_rows if m.user_id == viewer_id}
        recent_msgs = (
            await self._session.execute(
                select(
                    Message.conversation_id,
                    Message.sender_id,
                    Message.created_at,
                    Message.deleted_for_user_ids,
                ).where(
                    Message.conversation_id.in_(conv_ids),
                    Message.deleted_at.is_(None),
                    Message.unsent_at.is_(None),
                    Message.sender_id != viewer_id,
                )
            )
        ).all()
        unread_counts: dict[uuid.UUID, int] = {cid: 0 for cid in conv_ids}
        viewer_id_str = str(viewer_id)
        for cid, _sender_id, created_at, hidden_ids in recent_msgs:
            if viewer_id_str in (hidden_ids or []):
                continue
            vm = viewer_members.get(cid)
            if vm is None:
                continue
            last_read = _as_utc(vm.last_read_at)
            msg_ts = _as_utc(created_at)
            if last_read is None or (msg_ts is not None and msg_ts > last_read):
                unread_counts[cid] = unread_counts.get(cid, 0) + 1

        results: list[ConversationOut] = []
        for conv in convs:
            m_rows = members_by_conv.get(conv.id, [])
            viewer_member = viewer_members.get(conv.id)
            members_out: list[ConversationMemberOut] = []
            for m in m_rows:
                a = authors.get(m.user_id)
                if a is None:
                    continue
                can_show = show_online_map.get(m.user_id, True)
                pres = presence_map.get(m.user_id)
                members_out.append(
                    ConversationMemberOut(
                        user_id=m.user_id,
                        username=a.username,
                        display_name=a.display_name,
                        avatar_url=a.avatar_url,
                        member_role=m.member_role,
                        is_online=online_map.get(m.user_id, False),
                        last_seen_at=pres.last_seen_at if (pres and can_show) else None,
                        last_read_message_id=m.last_read_message_id,
                    )
                )

            last_msg = last_msgs_by_id.get(conv.last_message_id) if conv.last_message_id else None
            last_preview = self._preview_for_message(last_msg) if last_msg else None
            av_media = avatar_media_map.get(conv.avatar_media_id) if conv.avatar_media_id else None

            results.append(
                ConversationOut(
                    id=conv.id,
                    conv_type=conv.conv_type,
                    title=conv.title,
                    avatar_media_id=conv.avatar_media_id,
                    avatar_url=(av_media.thumbnail_url or av_media.public_url)
                    if av_media
                    else None,
                    last_message_id=conv.last_message_id,
                    last_message_at=conv.last_message_at,
                    last_message_preview=last_preview,
                    unread_count=unread_counts.get(conv.id, 0),
                    is_pinned=bool(viewer_member.is_pinned) if viewer_member else False,
                    is_archived=bool(viewer_member.is_archived) if viewer_member else False,
                    muted_until=viewer_member.muted_until if viewer_member else None,
                    pinned_messages_count=pin_counts.get(conv.id, 0),
                    members=members_out,
                )
            )
        return results

    async def _hydrate_conversation(
        self, conv: Conversation, viewer_id: uuid.UUID
    ) -> ConversationOut:
        return (await self._hydrate_conversations([conv], viewer_id))[0]

    async def create_or_get_conversation(
        self, creator_id: uuid.UUID, payload: CreateConversationRequest
    ) -> ConversationOut:
        await rate_limiter.check(f"rl:conv:create:{creator_id}", limit=25, window_seconds=600)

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
            if payload.conv_type == "GROUP" and not await self._users.can_add_to_group(
                creator_id, target_id
            ):
                raise ForbiddenError(
                    code="GROUP_ADD_RESTRICTED",
                    message="Quyền riêng tư của người dùng không cho phép thêm vào nhóm chat.",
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
                # Khôi phục trạng thái archived nếu người dùng chủ động mở lại hội thoại 1-1
                vm = (
                    await self._session.execute(
                        select(ConversationMember).where(
                            ConversationMember.conversation_id == existing.id,
                            ConversationMember.user_id == creator_id,
                        )
                    )
                ).scalar_one_or_none()
                if vm is not None and vm.is_archived:
                    vm.is_archived = False
                    vm.archived_at = None
                    await self._session.commit()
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
            conv_out = await self._hydrate_conversation(conv, creator_id)
            await ws_manager.send_to_users(
                [creator_id, others[0]],
                "conversation:created",
                conv_out.model_dump(mode="json"),
                conversation_id=conv.id,
                sender_id=creator_id,
            )
            return conv_out

        # GROUP
        if len(others) + 1 > 100:
            raise ValidationAppError(
                code="GROUP_SIZE_EXCEEDED", message="Nhóm chat tối đa 100 thành viên."
            )
        avatar_media_id = None
        if payload.avatar_media_id is not None:
            await self._media.require_owned_ready_media(
                owner_id=creator_id,
                media_id=payload.avatar_media_id,
                allowed_kinds=("IMAGE", "AVATAR"),
            )
            avatar_media_id = payload.avatar_media_id

        clean_title = _sanitize_text(payload.title or "") or "Nhóm chat mới"
        conv = Conversation(
            id=generate_uuid7(),
            conv_type="GROUP",
            title=clean_title[:100],
            avatar_media_id=avatar_media_id,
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

        conv_out = await self._hydrate_conversation(conv, creator_id)
        all_ids = [creator_id, *others]
        await ws_manager.send_to_users(
            all_ids,
            "conversation:created",
            conv_out.model_dump(mode="json"),
            conversation_id=conv.id,
            sender_id=creator_id,
        )
        for uid in others:
            await event_bus.publish(
                DomainEvent(
                    event_name="conversation.member_added",
                    payload={
                        "conversation_id": str(conv.id),
                        "title": conv.title or "Nhóm chat VYRO",
                        "actor_id": str(creator_id),
                        "target_user_id": str(uid),
                    },
                )
            )
        return conv_out

    async def list_conversations(
        self,
        user_id: uuid.UUID,
        *,
        q: str | None = None,
        archived: bool | None = None,
        limit: int = 50,
    ) -> list[ConversationOut]:
        stmt = (
            select(Conversation)
            .join(ConversationMember, Conversation.id == ConversationMember.conversation_id)
            .where(
                ConversationMember.user_id == user_id,
                ConversationMember.left_at.is_(None),
            )
        )
        if archived is not None:
            stmt = stmt.where(ConversationMember.is_archived.is_(archived))
        else:
            stmt = stmt.where(ConversationMember.is_archived.is_(False))

        stmt = stmt.order_by(
            ConversationMember.is_pinned.desc(),
            ConversationMember.pinned_at.desc(),
            Conversation.last_message_at.desc(),
            Conversation.created_at.desc(),
        ).limit(limit)
        rows = list((await self._session.execute(stmt)).scalars().all())
        hydrated = await self._hydrate_conversations(rows, user_id)

        if q and q.strip():
            needle = q.strip().lower()
            filtered: list[ConversationOut] = []
            for item in hydrated:
                if item.title and needle in item.title.lower():
                    filtered.append(item)
                    continue
                if item.last_message_preview and needle in item.last_message_preview.lower():
                    filtered.append(item)
                    continue
                if any(
                    m.user_id != user_id
                    and (needle in m.username.lower() or needle in m.display_name.lower())
                    for m in item.members
                ):
                    filtered.append(item)
            return filtered
        return hydrated

    async def get_conversation(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> ConversationOut:
        await self._require_active_member(conversation_id, user_id)
        conv = (
            await self._session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
        ).scalar_one_or_none()
        if conv is None:
            raise NotFoundError(code="CONVERSATION_NOT_FOUND", message="Không tìm thấy hội thoại.")
        return await self._hydrate_conversation(conv, user_id)

    async def _add_members_internal(
        self,
        conv: Conversation,
        actor_id: uuid.UUID,
        target_ids: list[uuid.UUID],
    ) -> list[uuid.UUID]:
        active_cnt = int(
            (
                await self._session.execute(
                    select(func.count(ConversationMember.user_id)).where(
                        ConversationMember.conversation_id == conv.id,
                        ConversationMember.left_at.is_(None),
                    )
                )
            ).scalar_one()
        )
        added: list[uuid.UUID] = []
        for uid in dict.fromkeys(target_ids):
            if uid == actor_id:
                continue
            if not await self._users.can_message_user(actor_id, uid):
                raise ForbiddenError(
                    code="MESSAGING_PRIVACY_RESTRICTED",
                    message="Không thể thêm người dùng do cài đặt quyền riêng tư hoặc chặn.",
                )
            if not await self._users.can_add_to_group(actor_id, uid):
                raise ForbiddenError(
                    code="GROUP_ADD_RESTRICTED",
                    message="Quyền riêng tư của người dùng không cho phép thêm vào nhóm chat.",
                )
            existing_m = (
                await self._session.execute(
                    select(ConversationMember).where(
                        ConversationMember.conversation_id == conv.id,
                        ConversationMember.user_id == uid,
                    )
                )
            ).scalar_one_or_none()
            if existing_m is None:
                if active_cnt + len(added) >= 100:
                    raise ValidationAppError(
                        code="GROUP_SIZE_EXCEEDED", message="Nhóm chat tối đa 100 thành viên."
                    )
                self._session.add(
                    ConversationMember(conversation_id=conv.id, user_id=uid, member_role="MEMBER")
                )
                added.append(uid)
            elif existing_m.left_at is not None:
                if active_cnt + len(added) >= 100:
                    raise ValidationAppError(
                        code="GROUP_SIZE_EXCEEDED", message="Nhóm chat tối đa 100 thành viên."
                    )
                existing_m.left_at = None
                existing_m.member_role = "MEMBER"
                existing_m.joined_at = datetime.now(UTC)
                added.append(uid)
        return added

    async def add_members(
        self,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        user_ids: list[uuid.UUID],
    ) -> ConversationOut:
        member = await self._require_active_member(conversation_id, actor_id)
        conv = (
            await self._session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
        ).scalar_one()
        if conv.conv_type != "GROUP":
            raise ValidationAppError(
                code="NOT_A_GROUP", message="Chỉ nhóm chat mới có thể thêm thành viên."
            )
        if member.member_role not in ("OWNER", "ADMIN"):
            raise ForbiddenError(
                code="GROUP_ADMIN_REQUIRED",
                message="Chỉ trưởng nhóm hoặc quản trị viên mới được thêm thành viên.",
            )

        added = await self._add_members_internal(conv, actor_id, user_ids)
        await self._session.commit()

        conv_out = await self._hydrate_conversation(conv, actor_id)
        if added:
            active_ids = await self._get_active_member_ids(conv.id)
            await ws_manager.send_to_users(
                active_ids,
                "conversation:member_added",
                {
                    "conversation_id": str(conv.id),
                    "added_user_ids": [str(u) for u in added],
                    "actor_id": str(actor_id),
                },
                conversation_id=conv.id,
                sender_id=actor_id,
            )
            for uid in added:
                await event_bus.publish(
                    DomainEvent(
                        event_name="conversation.member_added",
                        payload={
                            "conversation_id": str(conv.id),
                            "title": conv.title or "Nhóm chat VYRO",
                            "actor_id": str(actor_id),
                            "target_user_id": str(uid),
                        },
                    )
                )
        return conv_out

    async def remove_member(
        self,
        actor_id: uuid.UUID,
        conversation_id: uuid.UUID,
        target_user_id: uuid.UUID,
    ) -> ConversationOut:
        actor_member = await self._require_active_member(conversation_id, actor_id)
        conv = (
            await self._session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
        ).scalar_one()
        if conv.conv_type != "GROUP":
            raise ValidationAppError(
                code="NOT_A_GROUP", message="Chỉ nhóm chat mới hỗ trợ xóa thành viên."
            )

        now = datetime.now(UTC)
        is_self_leave = target_user_id == actor_id
        if not is_self_leave and actor_member.member_role not in ("OWNER", "ADMIN"):
            raise ForbiddenError(
                code="GROUP_ADMIN_REQUIRED",
                message="Chỉ trưởng nhóm hoặc quản trị viên mới có quyền xóa thành viên.",
            )

        target_member = (
            await self._session.execute(
                select(ConversationMember).where(
                    ConversationMember.conversation_id == conv.id,
                    ConversationMember.user_id == target_user_id,
                    ConversationMember.left_at.is_(None),
                )
            )
        ).scalar_one_or_none()
        if target_member is None:
            raise NotFoundError(
                code="MEMBER_NOT_FOUND", message="Thành viên không tồn tại trong nhóm."
            )
        if not is_self_leave and target_member.member_role == "OWNER":
            raise ForbiddenError(code="CANNOT_REMOVE_OWNER", message="Không thể xóa trưởng nhóm.")
        if (
            not is_self_leave
            and actor_member.member_role == "ADMIN"
            and target_member.member_role == "ADMIN"
        ):
            raise ForbiddenError(
                code="OWNER_REQUIRED", message="Chỉ trưởng nhóm mới xóa được quản trị viên khác."
            )

        target_member.left_at = now
        # Nếu OWNER tự rời nhóm -> tự chuyển OWNER cho ADMIN hoặc thành viên lâu năm nhất
        if is_self_leave and target_member.member_role == "OWNER":
            next_owner = (
                await self._session.execute(
                    select(ConversationMember)
                    .where(
                        ConversationMember.conversation_id == conv.id,
                        ConversationMember.user_id != actor_id,
                        ConversationMember.left_at.is_(None),
                    )
                    .order_by(ConversationMember.joined_at.asc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if next_owner is not None:
                next_owner.member_role = "OWNER"
                target_member.member_role = "MEMBER"

        await self._session.commit()

        active_ids = await self._get_active_member_ids(conv.id)
        notify_ids = [*active_ids, target_user_id]
        await ws_manager.send_to_users(
            notify_ids,
            "conversation:member_removed",
            {
                "conversation_id": str(conv.id),
                "user_id": str(target_user_id),
                "actor_id": str(actor_id),
                "left": is_self_leave,
            },
            conversation_id=conv.id,
            sender_id=actor_id,
        )
        if is_self_leave:
            return ConversationOut(
                id=conv.id,
                conv_type=conv.conv_type,
                title=conv.title,
                avatar_media_id=conv.avatar_media_id,
                last_message_id=conv.last_message_id,
                last_message_at=conv.last_message_at,
                members=[],
            )
        return await self._hydrate_conversation(conv, actor_id)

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
        now = datetime.now(UTC)

        if payload.mute_minutes is not None:
            member.muted_until = (
                now + timedelta(minutes=payload.mute_minutes) if payload.mute_minutes > 0 else None
            )

        if payload.is_archived is not None:
            member.is_archived = payload.is_archived
            member.archived_at = now if payload.is_archived else None

        if payload.is_pinned is not None:
            member.is_pinned = payload.is_pinned
            member.pinned_at = now if payload.is_pinned else None

        if payload.leave and conv.conv_type == "GROUP":
            await self._session.commit()
            return await self.remove_member(user_id, conversation_id, user_id)

        group_changed = False
        added_ids: list[uuid.UUID] = []
        removed_uid: uuid.UUID | None = None

        wants_group_admin = any(
            [
                payload.title is not None,
                payload.avatar_media_id is not None,
                bool(payload.add_member_ids),
                payload.remove_member_id is not None,
                payload.transfer_owner_to_user_id is not None,
                payload.role_update is not None,
            ]
        )
        if wants_group_admin:
            if conv.conv_type != "GROUP":
                raise ValidationAppError(
                    code="NOT_A_GROUP",
                    message="Chỉ nhóm chat mới hỗ trợ thay đổi thông tin nhóm.",
                )
            if member.member_role not in ("OWNER", "ADMIN"):
                raise ForbiddenError(
                    code="GROUP_ADMIN_REQUIRED",
                    message="Bạn không có quyền quản trị nhóm này.",
                )

            if payload.title is not None:
                clean_title = _sanitize_text(payload.title)
                if not clean_title:
                    raise ValidationAppError(
                        code="INVALID_TITLE", message="Tên nhóm không được để trống."
                    )
                conv.title = clean_title[:100]
                group_changed = True

            if payload.avatar_media_id is not None:
                await self._media.require_owned_ready_media(
                    owner_id=user_id,
                    media_id=payload.avatar_media_id,
                    allowed_kinds=("IMAGE", "AVATAR"),
                )
                conv.avatar_media_id = payload.avatar_media_id
                group_changed = True

            if payload.add_member_ids:
                added_ids = await self._add_members_internal(conv, user_id, payload.add_member_ids)
                group_changed = group_changed or bool(added_ids)

            if payload.remove_member_id and payload.remove_member_id != user_id:
                rem = (
                    await self._session.execute(
                        select(ConversationMember).where(
                            ConversationMember.conversation_id == conv.id,
                            ConversationMember.user_id == payload.remove_member_id,
                            ConversationMember.left_at.is_(None),
                        )
                    )
                ).scalar_one_or_none()
                if rem is not None:
                    if rem.member_role == "OWNER":
                        raise ForbiddenError(
                            code="CANNOT_REMOVE_OWNER", message="Không thể xóa trưởng nhóm."
                        )
                    rem.left_at = now
                    removed_uid = payload.remove_member_id
                    group_changed = True

            if payload.transfer_owner_to_user_id is not None:
                if member.member_role != "OWNER":
                    raise ForbiddenError(
                        code="OWNER_REQUIRED",
                        message="Chỉ trưởng nhóm hiện tại mới được chuyển quyền trưởng nhóm.",
                    )
                new_owner = (
                    await self._session.execute(
                        select(ConversationMember).where(
                            ConversationMember.conversation_id == conv.id,
                            ConversationMember.user_id == payload.transfer_owner_to_user_id,
                            ConversationMember.left_at.is_(None),
                        )
                    )
                ).scalar_one_or_none()
                if new_owner is None:
                    raise NotFoundError(
                        code="MEMBER_NOT_FOUND", message="Thành viên được chọn không ở trong nhóm."
                    )
                member.member_role = "ADMIN"
                new_owner.member_role = "OWNER"
                group_changed = True

            if payload.role_update is not None:
                if member.member_role != "OWNER":
                    raise ForbiddenError(
                        code="OWNER_REQUIRED",
                        message="Chỉ trưởng nhóm mới có thể phân quyền quản trị viên.",
                    )
                target_m = (
                    await self._session.execute(
                        select(ConversationMember).where(
                            ConversationMember.conversation_id == conv.id,
                            ConversationMember.user_id == payload.role_update.user_id,
                            ConversationMember.left_at.is_(None),
                        )
                    )
                ).scalar_one_or_none()
                if target_m is None:
                    raise NotFoundError(
                        code="MEMBER_NOT_FOUND", message="Không tìm thấy thành viên."
                    )
                if target_m.user_id != user_id:
                    target_m.member_role = payload.role_update.member_role
                    group_changed = True

        await self._session.commit()
        conv_out = await self._hydrate_conversation(conv, user_id)

        if group_changed:
            active_ids = await self._get_active_member_ids(conv.id)
            await ws_manager.send_to_users(
                active_ids,
                "conversation:updated",
                conv_out.model_dump(mode="json"),
                conversation_id=conv.id,
                sender_id=user_id,
            )
            if added_ids:
                await ws_manager.send_to_users(
                    active_ids,
                    "conversation:member_added",
                    {
                        "conversation_id": str(conv.id),
                        "added_user_ids": [str(u) for u in added_ids],
                        "actor_id": str(user_id),
                    },
                    conversation_id=conv.id,
                    sender_id=user_id,
                )
                for uid in added_ids:
                    await event_bus.publish(
                        DomainEvent(
                            event_name="conversation.member_added",
                            payload={
                                "conversation_id": str(conv.id),
                                "title": conv.title or "Nhóm chat VYRO",
                                "actor_id": str(user_id),
                                "target_user_id": str(uid),
                            },
                        )
                    )
            if removed_uid is not None:
                await ws_manager.send_to_users(
                    [*active_ids, removed_uid],
                    "conversation:member_removed",
                    {
                        "conversation_id": str(conv.id),
                        "user_id": str(removed_uid),
                        "actor_id": str(user_id),
                        "left": False,
                    },
                    conversation_id=conv.id,
                    sender_id=user_id,
                )

        return conv_out

    async def _hydrate_messages(
        self, msgs: list[Message], viewer_id: uuid.UUID
    ) -> list[MessageOut]:
        if not msgs:
            return []
        settings = get_settings()
        sender_ids = [m.sender_id for m in msgs if m.sender_id is not None]
        msg_ids = [m.id for m in msgs]

        # Reply snippets
        reply_ids = list({m.reply_to_message_id for m in msgs if m.reply_to_message_id is not None})
        reply_map: dict[uuid.UUID, Message] = {}
        if reply_ids:
            r_rows = (
                (await self._session.execute(select(Message).where(Message.id.in_(reply_ids))))
                .scalars()
                .all()
            )
            reply_map = {r.id: r for r in r_rows}
            for r in r_rows:
                if r.sender_id is not None:
                    sender_ids.append(r.sender_id)

        authors = await self._users.get_author_summaries(sender_ids)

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
            public_url = ms.public_url if ms else None
            if ms is not None and public_url is None:
                public_url = f"{settings.api_prefix}/media/{a.media_id}/private/original"
            att_by_msg.setdefault(a.message_id, []).append(
                MessageAttachmentOut(
                    id=a.id,
                    media_id=a.media_id,
                    attachment_kind=a.attachment_kind,
                    file_name=a.file_name,
                    mime_type=a.mime_type or (ms.mime_type if ms else None),
                    size_bytes=a.size_bytes or (ms.size_bytes if ms else 0),
                    duration_ms=a.duration_ms or (ms.duration_ms if ms else None),
                    public_url=public_url,
                    thumbnail_url=ms.thumbnail_url if ms else None,
                )
            )

        # Reactions
        react_rows = (
            (
                await self._session.execute(
                    select(MessageReaction)
                    .where(MessageReaction.message_id.in_(msg_ids))
                    .order_by(MessageReaction.created_at.asc())
                )
            )
            .scalars()
            .all()
        )
        reacts_by_msg: dict[uuid.UUID, dict[str, list[uuid.UUID]]] = {}
        for react in react_rows:
            reacts_by_msg.setdefault(react.message_id, {}).setdefault(react.emoji, []).append(
                react.user_id
            )

        # Pinned status
        pin_rows = (
            (
                await self._session.execute(
                    select(MessagePin.message_id).where(MessagePin.message_id.in_(msg_ids))
                )
            )
            .scalars()
            .all()
        )
        pinned_set = set(pin_rows)

        # Receipts
        receipt_rows = (
            (
                await self._session.execute(
                    select(MessageReadReceipt).where(MessageReadReceipt.message_id.in_(msg_ids))
                )
            )
            .scalars()
            .all()
        )
        receipts_by_msg: dict[uuid.UUID, list[MessageReadReceipt]] = {}
        for rc in receipt_rows:
            receipts_by_msg.setdefault(rc.message_id, []).append(rc)

        out: list[MessageOut] = []
        for m in msgs:
            is_unsent = m.unsent_at is not None
            author = authors.get(m.sender_id) if m.sender_id else None

            reply_out: MessageReplySnippetOut | None = None
            if m.reply_to_message_id and m.reply_to_message_id in reply_map:
                rm = reply_map[m.reply_to_message_id]
                ra = authors.get(rm.sender_id) if rm.sender_id else None
                reply_out = MessageReplySnippetOut(
                    id=rm.id,
                    sender_id=rm.sender_id,
                    sender_username=ra.username if ra else None,
                    sender_display_name=ra.display_name if ra else None,
                    message_type=rm.message_type,
                    body="" if rm.unsent_at else rm.body[:120],
                    is_unsent=rm.unsent_at is not None,
                )

            react_list = [
                MessageReactionSummaryOut(
                    emoji=emoji,
                    count=len(uids),
                    reacted_by_me=viewer_id in uids,
                    user_ids=uids,
                )
                for emoji, uids in reacts_by_msg.get(m.id, {}).items()
            ]

            rc_list = receipts_by_msg.get(m.id, [])
            read_uids = [
                rc.user_id for rc in rc_list if rc.read_at is not None and rc.user_id != m.sender_id
            ]
            deliv_uids = [
                rc.user_id
                for rc in rc_list
                if (rc.delivered_at is not None or rc.read_at is not None)
                and rc.user_id != m.sender_id
            ]
            computed_status = m.status
            if computed_status != "FAILED":
                if read_uids:
                    computed_status = "READ"
                elif deliv_uids:
                    computed_status = "DELIVERED"
                else:
                    computed_status = "SENT"

            out.append(
                MessageOut(
                    id=m.id,
                    conversation_id=m.conversation_id,
                    sender_id=m.sender_id,
                    sender_username=author.username if author else None,
                    sender_display_name=author.display_name if author else None,
                    sender_avatar_url=author.avatar_url if author else None,
                    message_type=m.message_type,
                    body="" if is_unsent else m.body,
                    status=computed_status,
                    reply_to_message_id=m.reply_to_message_id,
                    reply_to=reply_out,
                    forwarded_from_message_id=m.forwarded_from_message_id,
                    shared_post_id=None if is_unsent else m.shared_post_id,
                    client_msg_id=m.client_msg_id,
                    attachments=[] if is_unsent else att_by_msg.get(m.id, []),
                    reactions=[] if is_unsent else react_list,
                    is_pinned=(m.id in pinned_set) and not is_unsent,
                    delivered_count=len(deliv_uids),
                    read_count=len(read_uids),
                    read_by_user_ids=read_uids,
                    edited_at=m.edited_at,
                    unsent_at=m.unsent_at,
                    created_at=m.created_at,
                )
            )
        return out

    async def list_messages(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        *,
        limit: int = 50,
        before_id: uuid.UUID | None = None,
        after_id: uuid.UUID | None = None,
    ) -> list[MessageOut]:
        await self._require_active_member(conversation_id, user_id)
        stmt = select(Message).where(
            Message.conversation_id == conversation_id,
            Message.deleted_at.is_(None),
        )
        if before_id is not None:
            anchor = await self._get_message_or_404(before_id)
            if anchor.conversation_id == conversation_id:
                stmt = stmt.where(
                    or_(
                        Message.created_at < anchor.created_at,
                        (Message.created_at == anchor.created_at) & (Message.id < anchor.id),
                    )
                )
        if after_id is not None:
            anchor_after = await self._get_message_or_404(after_id)
            if anchor_after.conversation_id == conversation_id:
                stmt = stmt.where(
                    or_(
                        Message.created_at > anchor_after.created_at,
                        (Message.created_at == anchor_after.created_at)
                        & (Message.id > anchor_after.id),
                    )
                )

        # Fetch oversized slightly if filtering hidden messages per-user
        rows = list(
            (
                await self._session.execute(
                    stmt.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit * 2)
                )
            )
            .scalars()
            .all()
        )
        uid_str = str(user_id)
        visible = [r for r in rows if uid_str not in (r.deleted_for_user_ids or [])][:limit]
        visible.reverse()
        return await self._hydrate_messages(visible, user_id)

    async def search_messages(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        *,
        q: str,
        limit: int = 30,
    ) -> list[MessageOut]:
        await self._require_active_member(conversation_id, user_id)
        needle = _sanitize_text(q)
        if not needle:
            return []
        rows = list(
            (
                await self._session.execute(
                    select(Message)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.deleted_at.is_(None),
                        Message.unsent_at.is_(None),
                        Message.body.ilike(f"%{needle}%"),
                    )
                    .order_by(Message.created_at.desc())
                    .limit(limit * 2)
                )
            )
            .scalars()
            .all()
        )
        uid_str = str(user_id)
        visible = [r for r in rows if uid_str not in (r.deleted_for_user_ids or [])][:limit]
        visible.reverse()
        return await self._hydrate_messages(visible, user_id)

    async def list_pinned_messages(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID
    ) -> list[MessagePinOut]:
        await self._require_active_member(conversation_id, user_id)
        pins = list(
            (
                await self._session.execute(
                    select(MessagePin)
                    .where(MessagePin.conversation_id == conversation_id)
                    .order_by(MessagePin.pinned_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        if not pins:
            return []
        msg_ids = [p.message_id for p in pins]
        msgs = list(
            (
                await self._session.execute(
                    select(Message).where(
                        Message.id.in_(msg_ids),
                        Message.deleted_at.is_(None),
                        Message.unsent_at.is_(None),
                    )
                )
            )
            .scalars()
            .all()
        )
        hydrated_map = {m.id: m for m in await self._hydrate_messages(msgs, user_id)}
        out: list[MessagePinOut] = []
        for p in pins:
            hm = hydrated_map.get(p.message_id)
            if hm is None:
                continue
            out.append(
                MessagePinOut(
                    id=p.id,
                    conversation_id=p.conversation_id,
                    message_id=p.message_id,
                    pinned_by=p.pinned_by,
                    pinned_at=p.pinned_at,
                    message=hm,
                )
            )
        return out

    async def list_shared_attachments(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, limit: int = 50
    ) -> list[MessageAttachmentOut]:
        await self._require_active_member(conversation_id, user_id)
        settings = get_settings()
        rows = (
            (
                await self._session.execute(
                    select(MessageAttachment)
                    .join(Message, MessageAttachment.message_id == Message.id)
                    .where(
                        Message.conversation_id == conversation_id,
                        Message.deleted_at.is_(None),
                        Message.unsent_at.is_(None),
                    )
                    .order_by(Message.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        media_map = await self._media.get_media_map([a.media_id for a in rows])
        out: list[MessageAttachmentOut] = []
        for a in rows:
            ms = media_map.get(a.media_id)
            public_url = ms.public_url if ms else None
            if ms is not None and public_url is None:
                public_url = f"{settings.api_prefix}/media/{a.media_id}/private/original"
            out.append(
                MessageAttachmentOut(
                    id=a.id,
                    media_id=a.media_id,
                    attachment_kind=a.attachment_kind,
                    file_name=a.file_name,
                    mime_type=a.mime_type or (ms.mime_type if ms else None),
                    size_bytes=a.size_bytes or (ms.size_bytes if ms else 0),
                    duration_ms=a.duration_ms or (ms.duration_ms if ms else None),
                    public_url=public_url,
                    thumbnail_url=ms.thumbnail_url if ms else None,
                )
            )
        return out

    async def send_message(
        self,
        *,
        sender_id: uuid.UUID,
        conversation_id: uuid.UUID,
        payload: SendMessageRequest,
    ) -> MessageOut:
        settings = get_settings()
        await rate_limiter.check(
            f"rl:msg:send:{sender_id}",
            limit=settings.messaging_rate_limit_per_minute,
            window_seconds=60,
        )
        msg_restriction = await has_active_enforcement(
            self._session, sender_id, "MESSAGING_RESTRICTION"
        )
        if msg_restriction is not None:
            raise ForbiddenError(
                code="MESSAGING_RESTRICTED",
                message="Tài khoản của bạn đang bị hạn chế tính năng nhắn tin.",
            )
        await self._require_active_member(conversation_id, sender_id)
        conv = (
            await self._session.execute(
                select(Conversation).where(Conversation.id == conversation_id)
            )
        ).scalar_one()

        # Idempotency check
        existing = (
            await self._session.execute(
                select(Message).where(
                    Message.sender_id == sender_id,
                    Message.client_msg_id == payload.client_msg_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            return (await self._hydrate_messages([existing], sender_id))[0]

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
                if await self._users.is_restricted_for(oid, sender_id, "messages"):
                    raise ForbiddenError(
                        code="USER_RESTRICTED",
                        message="Người nhận đang hạn chế nhận tin nhắn từ tài khoản của bạn.",
                    )

        clean_body = _sanitize_text(payload.body)
        media_ids_to_attach = list(dict.fromkeys(payload.attachment_media_ids))

        # Validate forward source if present
        if payload.forwarded_from_message_id is not None:
            src_msg = await self._get_message_or_404(payload.forwarded_from_message_id)
            await self._require_active_member(src_msg.conversation_id, sender_id)
            if src_msg.unsent_at is not None:
                raise ValidationAppError(
                    code="CANNOT_FORWARD_UNSENT",
                    message="Không thể chuyển tiếp tin nhắn đã thu hồi.",
                )
            if not clean_body:
                clean_body = src_msg.body

        # Validate reply_to_message_id belongs to same conversation
        if payload.reply_to_message_id is not None:
            rep = await self._get_message_or_404(payload.reply_to_message_id)
            if rep.conversation_id != conv.id:
                raise ValidationAppError(
                    code="INVALID_REPLY_TARGET",
                    message="Chỉ có thể trả lời tin nhắn trong cùng cuộc trò chuyện.",
                )

        if (
            payload.message_type == "TEXT"
            and not clean_body
            and not media_ids_to_attach
            and payload.shared_post_id is None
        ):
            raise ValidationAppError(code="EMPTY_MESSAGE", message="Tin nhắn không được để trống.")

        media_summaries = {}
        if media_ids_to_attach:
            media_summaries = await self._media.verify_owned_media_ids(
                owner_id=sender_id, media_ids=media_ids_to_attach
            )
            for mid, ms in media_summaries.items():
                if ms.status != "READY":
                    raise ValidationAppError(
                        code="MEDIA_NOT_READY",
                        message=f"Tệp đính kèm {mid} chưa xử lý xong.",
                    )
        elif payload.message_type in ("MEDIA", "FILE", "VOICE"):
            raise ValidationAppError(
                code="ATTACHMENT_REQUIRED",
                message="Loại tin nhắn này cần có ít nhất một tệp media hợp lệ.",
            )

        now = datetime.now(UTC)
        msg = Message(
            id=generate_uuid7(),
            conversation_id=conv.id,
            sender_id=sender_id,
            message_type=payload.message_type,
            body=clean_body,
            status="SENT",
            reply_to_message_id=payload.reply_to_message_id,
            forwarded_from_message_id=payload.forwarded_from_message_id,
            shared_post_id=payload.shared_post_id,
            client_msg_id=payload.client_msg_id,
            created_at=now,
        )
        self._session.add(msg)
        await self._session.flush()

        for mid in media_ids_to_attach:
            ms = media_summaries[mid]
            kind = (
                "IMAGE"
                if ms.media_kind in ("IMAGE", "AVATAR", "COVER")
                else "VIDEO"
                if ms.media_kind == "VIDEO"
                else "VOICE"
                if ms.media_kind == "AUDIO" or payload.message_type == "VOICE"
                else "FILE"
            )
            self._session.add(
                MessageAttachment(
                    id=generate_uuid7(),
                    message_id=msg.id,
                    media_id=mid,
                    attachment_kind=kind,
                    file_name=ms.original_filename or f"{kind.lower()}_{mid}",
                    mime_type=ms.mime_type,
                    size_bytes=ms.size_bytes,
                    duration_ms=ms.duration_ms,
                )
            )

        conv.last_message_id = msg.id
        conv.last_message_at = now
        await self._session.commit()

        hydrated = (await self._hydrate_messages([msg], sender_id))[0]
        msg_payload = hydrated.model_dump(mode="json")

        member_ids = [m.user_id for m in active_members]
        await ws_manager.send_to_users(
            member_ids,
            "message:new",
            msg_payload,
            conversation_id=conv.id,
            sender_id=sender_id,
        )

        # Kiểm tra thành viên nào không bị mute để notification handler xử lý
        unmuted_recipient_ids = [
            str(m.user_id)
            for m in active_members
            if m.user_id != sender_id and (m.muted_until is None or _as_utc(m.muted_until) < now)  # type: ignore[operator]
        ]
        await event_bus.publish(
            DomainEvent(
                event_name="message.sent",
                payload={
                    "conversation_id": str(conv.id),
                    "conv_type": conv.conv_type,
                    "conv_title": conv.title,
                    "message_id": str(msg.id),
                    "sender_id": str(sender_id),
                    "sender_name": hydrated.sender_display_name
                    or hydrated.sender_username
                    or "VYRO",
                    "recipient_ids": unmuted_recipient_ids,
                },
            )
        )
        return hydrated

    async def edit_message(
        self,
        *,
        user_id: uuid.UUID,
        message_id: uuid.UUID,
        new_body: str,
    ) -> MessageOut:
        msg = await self._get_message_or_404(message_id)
        await self._require_active_member(msg.conversation_id, user_id)
        if msg.sender_id != user_id:
            raise ForbiddenError(
                code="NOT_MESSAGE_OWNER", message="Bạn chỉ có thể sửa tin nhắn của chính mình."
            )
        if msg.unsent_at is not None:
            raise ValidationAppError(
                code="CANNOT_EDIT_UNSENT", message="Không thể chỉnh sửa tin nhắn đã thu hồi."
            )
        clean_body = _sanitize_text(new_body)
        if not clean_body:
            raise ValidationAppError(code="EMPTY_MESSAGE", message="Nội dung sửa không được rỗng.")

        max_window = timedelta(minutes=get_settings().messaging_edit_window_minutes)
        created = _as_utc(msg.created_at)
        now = datetime.now(UTC)
        if created is not None and now - created > max_window:
            raise ValidationAppError(
                code="EDIT_WINDOW_EXPIRED",
                message="Đã quá thời gian cho phép chỉnh sửa tin nhắn.",
            )

        if clean_body != msg.body:
            self._session.add(
                MessageEdit(
                    id=generate_uuid7(),
                    message_id=msg.id,
                    editor_id=user_id,
                    previous_body=msg.body,
                    new_body=clean_body,
                    edited_at=now,
                )
            )
            msg.body = clean_body
            msg.edited_at = now
            await self._session.commit()

        hydrated = (await self._hydrate_messages([msg], user_id))[0]
        member_ids = await self._get_active_member_ids(msg.conversation_id)
        await ws_manager.send_to_users(
            member_ids,
            "message:updated",
            hydrated.model_dump(mode="json"),
            conversation_id=msg.conversation_id,
            sender_id=user_id,
        )
        return hydrated

    async def delete_or_unsend_message(
        self,
        *,
        user_id: uuid.UUID,
        message_id: uuid.UUID,
        scope: str = "unsend",
    ) -> dict[str, object]:
        msg = await self._get_message_or_404(message_id)
        member = await self._require_active_member(msg.conversation_id, user_id)
        now = datetime.now(UTC)

        if scope == "for_me":
            uid_str = str(user_id)
            hidden = list(msg.deleted_for_user_ids or [])
            if uid_str not in hidden:
                hidden.append(uid_str)
                msg.deleted_for_user_ids = hidden
                await self._session.commit()
            return {"deleted": True, "scope": "for_me", "message_id": str(msg.id)}

        # unsend for everyone
        if msg.sender_id != user_id and member.member_role not in ("OWNER", "ADMIN"):
            raise ForbiddenError(
                code="NOT_MESSAGE_OWNER",
                message="Bạn không có quyền thu hồi tin nhắn của người khác.",
            )
        max_unsend = timedelta(minutes=get_settings().messaging_unsend_window_minutes)
        created = _as_utc(msg.created_at)
        if (
            msg.sender_id == user_id
            and member.member_role not in ("OWNER", "ADMIN")
            and created is not None
            and now - created > max_unsend
        ):
            raise ValidationAppError(
                code="UNSEND_WINDOW_EXPIRED",
                message="Đã quá thời hạn thu hồi tin nhắn.",
            )

        msg.unsent_at = now
        msg.body = ""
        msg.shared_post_id = None
        await self._session.execute(delete(MessagePin).where(MessagePin.message_id == msg.id))
        await self._session.commit()

        member_ids = await self._get_active_member_ids(msg.conversation_id)
        await ws_manager.send_to_users(
            member_ids,
            "message:deleted",
            {
                "id": str(msg.id),
                "message_id": str(msg.id),
                "conversation_id": str(msg.conversation_id),
                "scope": "unsend",
                "unsent_at": now.isoformat(),
            },
            conversation_id=msg.conversation_id,
            sender_id=user_id,
        )
        return {"deleted": True, "scope": "unsend", "message_id": str(msg.id)}

    async def add_reaction(
        self, *, user_id: uuid.UUID, message_id: uuid.UUID, emoji: str
    ) -> MessageOut:
        msg = await self._get_message_or_404(message_id)
        await self._require_active_member(msg.conversation_id, user_id)
        if msg.unsent_at is not None:
            raise ValidationAppError(
                code="CANNOT_REACT_UNSENT", message="Không thể thả cảm xúc tin nhắn đã thu hồi."
            )
        clean_emoji = _sanitize_text(emoji)[:32]
        if not clean_emoji:
            raise ValidationAppError(
                code="INVALID_EMOJI", message="Biểu tượng cảm xúc không hợp lệ."
            )

        existing = (
            await self._session.execute(
                select(MessageReaction).where(
                    MessageReaction.message_id == msg.id,
                    MessageReaction.user_id == user_id,
                    MessageReaction.emoji == clean_emoji,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            self._session.add(
                MessageReaction(
                    id=generate_uuid7(),
                    message_id=msg.id,
                    user_id=user_id,
                    emoji=clean_emoji,
                )
            )
            await self._session.commit()

        hydrated = (await self._hydrate_messages([msg], user_id))[0]
        member_ids = await self._get_active_member_ids(msg.conversation_id)
        await ws_manager.send_to_users(
            member_ids,
            "message:reaction",
            {
                "conversation_id": str(msg.conversation_id),
                "message_id": str(msg.id),
                "user_id": str(user_id),
                "emoji": clean_emoji,
                "action": "added",
                "reactions": [r.model_dump(mode="json") for r in hydrated.reactions],
            },
            conversation_id=msg.conversation_id,
            sender_id=user_id,
        )
        return hydrated

    async def remove_reaction(
        self, *, user_id: uuid.UUID, message_id: uuid.UUID, emoji: str | None = None
    ) -> MessageOut:
        msg = await self._get_message_or_404(message_id)
        await self._require_active_member(msg.conversation_id, user_id)
        stmt = delete(MessageReaction).where(
            MessageReaction.message_id == msg.id,
            MessageReaction.user_id == user_id,
        )
        if emoji:
            stmt = stmt.where(MessageReaction.emoji == _sanitize_text(emoji))
        await self._session.execute(stmt)
        await self._session.commit()

        hydrated = (await self._hydrate_messages([msg], user_id))[0]
        member_ids = await self._get_active_member_ids(msg.conversation_id)
        await ws_manager.send_to_users(
            member_ids,
            "message:reaction",
            {
                "conversation_id": str(msg.conversation_id),
                "message_id": str(msg.id),
                "user_id": str(user_id),
                "emoji": emoji,
                "action": "removed",
                "reactions": [r.model_dump(mode="json") for r in hydrated.reactions],
            },
            conversation_id=msg.conversation_id,
            sender_id=user_id,
        )
        return hydrated

    async def pin_message(
        self, *, user_id: uuid.UUID, message_id: uuid.UUID, pin: bool = True
    ) -> MessageOut:
        msg = await self._get_message_or_404(message_id)
        await self._require_active_member(msg.conversation_id, user_id)
        if msg.unsent_at is not None and pin:
            raise ValidationAppError(
                code="CANNOT_PIN_UNSENT", message="Không thể ghim tin nhắn đã thu hồi."
            )

        existing = (
            await self._session.execute(
                select(MessagePin).where(
                    MessagePin.conversation_id == msg.conversation_id,
                    MessagePin.message_id == msg.id,
                )
            )
        ).scalar_one_or_none()
        if pin and existing is None:
            self._session.add(
                MessagePin(
                    id=generate_uuid7(),
                    conversation_id=msg.conversation_id,
                    message_id=msg.id,
                    pinned_by=user_id,
                )
            )
            await self._session.commit()
        elif not pin and existing is not None:
            await self._session.delete(existing)
            await self._session.commit()

        hydrated = (await self._hydrate_messages([msg], user_id))[0]
        member_ids = await self._get_active_member_ids(msg.conversation_id)
        await ws_manager.send_to_users(
            member_ids,
            "conversation:updated",
            {
                "conversation_id": str(msg.conversation_id),
                "pinned_message_id": str(msg.id),
                "is_pinned": pin,
            },
            conversation_id=msg.conversation_id,
            sender_id=user_id,
        )
        return hydrated

    async def mark_delivered(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_ids: list[uuid.UUID],
        device_id: str | None = None,
    ) -> int:
        await self._require_active_member(conversation_id, user_id)
        now = datetime.now(UTC)

        if message_ids:
            msgs = list(
                (
                    await self._session.execute(
                        select(Message).where(
                            Message.conversation_id == conversation_id,
                            Message.id.in_(message_ids),
                            Message.sender_id != user_id,
                            Message.deleted_at.is_(None),
                        )
                    )
                )
                .scalars()
                .all()
            )
        else:
            msgs = list(
                (
                    await self._session.execute(
                        select(Message)
                        .where(
                            Message.conversation_id == conversation_id,
                            Message.sender_id != user_id,
                            Message.deleted_at.is_(None),
                        )
                        .order_by(Message.created_at.desc())
                        .limit(50)
                    )
                )
                .scalars()
                .all()
            )

        if not msgs:
            return 0
        mids = [m.id for m in msgs]
        existing_rows = (
            (
                await self._session.execute(
                    select(MessageReadReceipt).where(
                        MessageReadReceipt.message_id.in_(mids),
                        MessageReadReceipt.user_id == user_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        existing_by_mid = {r.message_id: r for r in existing_rows}

        updated_ids: list[uuid.UUID] = []
        for m in msgs:
            rc = existing_by_mid.get(m.id)
            if rc is None:
                self._session.add(
                    MessageReadReceipt(
                        id=generate_uuid7(),
                        message_id=m.id,
                        conversation_id=conversation_id,
                        user_id=user_id,
                        delivered_at=now,
                        device_id=device_id,
                    )
                )
                if m.status == "SENT":
                    m.status = "DELIVERED"
                updated_ids.append(m.id)
            elif rc.delivered_at is None:
                rc.delivered_at = now
                if device_id:
                    rc.device_id = device_id
                if m.status == "SENT":
                    m.status = "DELIVERED"
                updated_ids.append(m.id)

        if updated_ids:
            await self._session.commit()
            member_ids = await self._get_active_member_ids(conversation_id)
            await ws_manager.send_to_users(
                member_ids,
                "message:delivered",
                {
                    "conversation_id": str(conversation_id),
                    "user_id": str(user_id),
                    "message_ids": [str(mid) for mid in updated_ids],
                    "delivered_at": now.isoformat(),
                    "device_id": device_id,
                },
                conversation_id=conversation_id,
                sender_id=user_id,
            )
        return len(updated_ids)

    async def mark_read(
        self,
        *,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        message_id: uuid.UUID,
        device_id: str | None = None,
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
        msg_ts = _as_utc(msg.created_at)
        prev_read_ts = _as_utc(member.last_read_at)
        if prev_read_ts is None or (msg_ts is not None and msg_ts >= prev_read_ts):
            member.last_read_message_id = msg.id
            member.last_read_at = now

        # Upsert receipts idempotently cho tất cả tin nhắn tới thời điểm message_id của người khác
        unread_msgs = (
            (
                await self._session.execute(
                    select(Message).where(
                        Message.conversation_id == conversation_id,
                        Message.created_at <= msg.created_at,
                        Message.deleted_at.is_(None),
                        Message.sender_id != user_id,
                    )
                )
            )
            .scalars()
            .all()
        )
        if unread_msgs:
            umids = [m.id for m in unread_msgs]
            existing_rows = (
                (
                    await self._session.execute(
                        select(MessageReadReceipt).where(
                            MessageReadReceipt.message_id.in_(umids),
                            MessageReadReceipt.user_id == user_id,
                        )
                    )
                )
                .scalars()
                .all()
            )
            existing_map = {r.message_id: r for r in existing_rows}
            for m in unread_msgs:
                rc = existing_map.get(m.id)
                if rc is None:
                    self._session.add(
                        MessageReadReceipt(
                            id=generate_uuid7(),
                            message_id=m.id,
                            conversation_id=conversation_id,
                            user_id=user_id,
                            delivered_at=now,
                            read_at=now,
                            device_id=device_id,
                        )
                    )
                else:
                    if rc.delivered_at is None:
                        rc.delivered_at = now
                    if rc.read_at is None:
                        rc.read_at = now
                    if device_id:
                        rc.device_id = device_id
                m.status = "READ"

        await self._session.commit()

        # Phát cho cả peer lẫn thiết bị khác của chính người đọc để đồng bộ badge đa thiết bị
        active_members = await self._get_active_member_ids(conversation_id)
        await ws_manager.send_to_users(
            active_members,
            "message:read",
            {
                "conversation_id": str(conversation_id),
                "user_id": str(user_id),
                "message_id": str(message_id),
                "read_at": now.isoformat(),
                "device_id": device_id,
            },
            conversation_id=conversation_id,
            sender_id=user_id,
        )

    async def get_message_receipts(
        self, *, user_id: uuid.UUID, message_id: uuid.UUID
    ) -> list[MessageReceiptOut]:
        msg = await self._get_message_or_404(message_id)
        await self._require_active_member(msg.conversation_id, user_id)
        rows = (
            (
                await self._session.execute(
                    select(MessageReadReceipt).where(MessageReadReceipt.message_id == msg.id)
                )
            )
            .scalars()
            .all()
        )
        authors = await self._users.get_author_summaries([r.user_id for r in rows])
        out: list[MessageReceiptOut] = []
        for r in rows:
            a = authors.get(r.user_id)
            if a is None:
                continue
            out.append(
                MessageReceiptOut(
                    user_id=r.user_id,
                    username=a.username,
                    display_name=a.display_name,
                    avatar_url=a.avatar_url,
                    delivered_at=r.delivered_at,
                    read_at=r.read_at,
                    device_id=r.device_id,
                )
            )
        return out
