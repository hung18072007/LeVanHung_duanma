import re
import uuid

from sqlalchemy import select

from core_shared.database import get_session_factory
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.ws_manager import ws_manager
from modules.notifications.service import NotificationService
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User

_MENTION_RE = re.compile(r"(?<![\w.])@([a-zA-Z0-9_.]{3,30})")


async def _on_user_followed(event: DomainEvent) -> None:
    follower_id = uuid.UUID(str(event.payload["follower_id"]))
    following_id = uuid.UUID(str(event.payload["following_id"]))
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=following_id,
            actor_id=follower_id,
            notif_type="FOLLOW",
            category="SOCIAL",
            entity_type="user",
            entity_id=follower_id,
            payload_json={"text": "đã bắt đầu theo dõi bạn"},
            dedup_key=f"follow:{follower_id}:{following_id}",
        )


async def _on_post_liked(event: DomainEvent) -> None:
    author_id_str = event.payload.get("author_id")
    if not author_id_str:
        return
    actor_id = uuid.UUID(str(event.payload["user_id"]))
    author_id = uuid.UUID(str(author_id_str))
    post_id = uuid.UUID(str(event.payload["post_id"]))
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=author_id,
            actor_id=actor_id,
            notif_type="POST_LIKE",
            category="SOCIAL",
            entity_type="post",
            entity_id=post_id,
            payload_json={"text": "đã thích bài viết của bạn"},
            dedup_key=f"like:{actor_id}:{post_id}",
        )


async def _on_post_commented(event: DomainEvent) -> None:
    recipient_id = uuid.UUID(str(event.payload["recipient_id"]))
    actor_id = uuid.UUID(str(event.payload["actor_id"]))
    post_id = uuid.UUID(str(event.payload["post_id"]))
    is_reply = bool(event.payload.get("is_reply"))
    content = str(event.payload.get("content") or "")
    async with get_session_factory()() as session:
        svc = NotificationService(session)
        await svc.create_and_push(
            recipient_id=recipient_id,
            actor_id=actor_id,
            notif_type="REPLY" if is_reply else "COMMENT",
            category="SOCIAL",
            entity_type="post",
            entity_id=post_id,
            payload_json={
                "text": "đã trả lời bình luận của bạn"
                if is_reply
                else "đã bình luận bài viết của bạn"
            },
        )

        # Phát hiện @username mention trong bình luận và thông báo (trừ actor & người đã nhận)
        handles = list(dict.fromkeys(h.lower() for h in _MENTION_RE.findall(content)))[:10]
        if handles:
            mentioned_rows = (
                (
                    await session.execute(
                        select(User.id).where(
                            User.username.in_(handles),
                            User.deleted_at.is_(None),
                            User.status == "ACTIVE",
                        )
                    )
                )
                .scalars()
                .all()
            )
            users_facade = UsersFacade(session)
            for m_uid in mentioned_rows:
                if m_uid in (actor_id, recipient_id):
                    continue
                if await users_facade.is_blocked_pair(actor_id, m_uid):
                    continue
                await svc.create_and_push(
                    recipient_id=m_uid,
                    actor_id=actor_id,
                    notif_type="COMMENT_MENTION",
                    category="SOCIAL",
                    entity_type="post",
                    entity_id=post_id,
                    payload_json={"text": "đã nhắc đến bạn trong một bình luận"},
                    dedup_key=f"mention:{actor_id}:{post_id}:{m_uid}",
                )


async def _on_media_ready(event: DomainEvent) -> None:
    owner_id = uuid.UUID(str(event.payload["owner_id"]))
    media_id = uuid.UUID(str(event.payload["media_id"]))
    await ws_manager.send_to_user(
        owner_id,
        "media.status",
        {"media_id": str(media_id), "status": "READY"},
    )


async def _on_post_shared(event: DomainEvent) -> None:
    author_id_str = event.payload.get("author_id")
    actor_id_str = event.payload.get("user_id")
    if not author_id_str or not actor_id_str:
        return
    actor_id = uuid.UUID(str(actor_id_str))
    author_id = uuid.UUID(str(author_id_str))
    post_id = uuid.UUID(str(event.payload["post_id"]))
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=author_id,
            actor_id=actor_id,
            notif_type="POST_SHARE",
            category="SOCIAL",
            entity_type="post",
            entity_id=post_id,
            payload_json={"text": "đã chia sẻ bài viết của bạn"},
            dedup_key=f"share:{actor_id}:{post_id}",
        )


async def _on_message_sent(event: DomainEvent) -> None:
    sender_id_str = event.payload.get("sender_id")
    conv_id_str = event.payload.get("conversation_id")
    recipient_ids = event.payload.get("recipient_ids") or []
    if not sender_id_str or not conv_id_str or not recipient_ids:
        return
    sender_id = uuid.UUID(str(sender_id_str))
    conv_id = uuid.UUID(str(conv_id_str))
    sender_name = str(event.payload.get("sender_name") or "Thành viên VYRO")
    conv_title = event.payload.get("conv_title")
    conv_label = f" trong {conv_title}" if conv_title else ""

    async with get_session_factory()() as session:
        svc = NotificationService(session)
        for rid_str in recipient_ids:
            rid = uuid.UUID(str(rid_str))
            await svc.create_and_push(
                recipient_id=rid,
                actor_id=sender_id,
                notif_type="NEW_MESSAGE",
                category="MESSAGE",
                entity_type="conversation",
                entity_id=conv_id,
                payload_json={
                    "text": f"đã gửi tin nhắn mới{conv_label}",
                    "sender_name": sender_name,
                    "conversation_id": str(conv_id),
                },
                dedup_key=f"msg:{conv_id}:{sender_id}",
                dedup_window_seconds=20,
            )


async def _on_group_member_added(event: DomainEvent) -> None:
    conv_id = uuid.UUID(str(event.payload["conversation_id"]))
    actor_id = uuid.UUID(str(event.payload["actor_id"]))
    target_id = uuid.UUID(str(event.payload["target_user_id"]))
    title = str(event.payload.get("title") or "Nhóm chat VYRO")
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=target_id,
            actor_id=actor_id,
            notif_type="GROUP_INVITE",
            category="GROUP",
            entity_type="conversation",
            entity_id=conv_id,
            payload_json={"text": f'đã thêm bạn vào nhóm "{title}"'},
            dedup_key=f"group_invite:{conv_id}:{target_id}",
        )


async def _on_ai_agent_result(event: DomainEvent) -> None:
    user_id = uuid.UUID(str(event.payload["user_id"]))
    task_id = uuid.UUID(str(event.payload["task_id"]))
    status = str(event.payload.get("status") or "COMPLETED")
    title = str(event.payload.get("title") or "Tác vụ AI Agent")
    status_text = "Hoàn tất" if status == "COMPLETED" else f"Cần kiểm tra ({status})"
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=user_id,
            actor_id=None,
            notif_type="AI_AGENT_RESULT",
            category="AI_AGENT",
            entity_type="ai_task",
            entity_id=task_id,
            payload_json={
                "text": f"{title}: {status_text}",
                "status": status,
            },
            dedup_key=f"ai_result:{task_id}:{status}",
        )


async def _on_account_security(event: DomainEvent) -> None:
    user_id = uuid.UUID(str(event.payload["user_id"]))
    text = str(event.payload.get("text") or "Tài khoản của bạn vừa có thay đổi bảo mật.")
    action = str(event.payload.get("action") or "SECURITY_UPDATE")
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=user_id,
            actor_id=None,
            notif_type="ACCOUNT_SECURITY",
            category="ACCOUNT",
            entity_type="user",
            entity_id=user_id,
            payload_json={"text": text, "action": action},
            dedup_key=f"acct_sec:{user_id}:{action}",
            dedup_window_seconds=30,
        )


async def _on_trust_safety_event(event: DomainEvent) -> None:
    user_id_str = event.payload.get("user_id")
    if not user_id_str:
        return
    user_id = uuid.UUID(str(user_id_str))
    mapping: dict[str, tuple[str, str, str]] = {
        "trust_safety.report_received": (
            "REPORT_RECEIVED",
            "SYSTEM",
            "Báo cáo của bạn đã được hệ thống Trust & Safety tiếp nhận xem xét.",
        ),
        "trust_safety.report_status_changed": (
            "REPORT_STATUS_CHANGED",
            "SYSTEM",
            f"Trạng thái báo cáo của bạn đã cập nhật: {event.payload.get('status', 'UPDATED')}.",
        ),
        "trust_safety.content_removed": (
            "CONTENT_REMOVED",
            "ACCOUNT",
            "Một nội dung của bạn đã bị xử lý do vi phạm Tiêu chuẩn cộng đồng. "
            "Bạn có thể gửi khiếu nại.",
        ),
        "trust_safety.account_restricted": (
            "ACCOUNT_RESTRICTED",
            "ACCOUNT",
            "Tài khoản của bạn nhận cảnh báo/hạn chế "
            f"({event.payload.get('level', 'RESTRICTION')}).",
        ),
        "trust_safety.account_suspended": (
            "ACCOUNT_SUSPENDED",
            "ACCOUNT",
            "Trạng thái tài khoản của bạn đã thay đổi do vi phạm chính sách. "
            "Xem chi tiết và gửi khiếu nại nếu cần.",
        ),
        "trust_safety.appeal_received": (
            "APPEAL_RECEIVED",
            "ACCOUNT",
            "Đơn khiếu nại của bạn đã được tiếp nhận và sẽ do kiểm duyệt viên độc lập xem xét.",
        ),
        "trust_safety.appeal_decision": (
            "APPEAL_DECISION",
            "ACCOUNT",
            f"Kết quả khiếu nại của bạn: {event.payload.get('decision', 'RESOLVED')}.",
        ),
        "trust_safety.restriction_expired": (
            "RESTRICTION_EXPIRED",
            "ACCOUNT",
            "Hạn chế/tạm khóa trên tài khoản của bạn đã kết thúc và được khôi phục.",
        ),
    }
    notif_type, category, text = mapping[event.event_name]
    ref = (
        event.payload.get("report_id")
        or event.payload.get("appeal_id")
        or event.payload.get("level")
        or ""
    )
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=user_id,
            actor_id=None,
            notif_type=notif_type,
            category=category,
            entity_type="safety",
            entity_id=None,
            payload_json={"text": text},
            dedup_key=f"ts:{event.event_name}:{user_id}:{ref}",
            dedup_window_seconds=30,
        )


def register_notification_handlers() -> None:
    event_bus.clear()
    event_bus.subscribe("user.followed", _on_user_followed)
    event_bus.subscribe("post.liked", _on_post_liked)
    event_bus.subscribe("post.commented", _on_post_commented)
    event_bus.subscribe("post.shared", _on_post_shared)
    event_bus.subscribe("media.ready", _on_media_ready)
    event_bus.subscribe("message.sent", _on_message_sent)
    event_bus.subscribe("conversation.member_added", _on_group_member_added)
    event_bus.subscribe("ai_agent.task_finished", _on_ai_agent_result)
    event_bus.subscribe("account.security_alert", _on_account_security)
    for ts_ev in (
        "trust_safety.report_received",
        "trust_safety.report_status_changed",
        "trust_safety.content_removed",
        "trust_safety.account_restricted",
        "trust_safety.account_suspended",
        "trust_safety.appeal_received",
        "trust_safety.appeal_decision",
        "trust_safety.restriction_expired",
    ):
        event_bus.subscribe(ts_ev, _on_trust_safety_event)
