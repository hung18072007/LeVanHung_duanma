import uuid

from core_shared.database import get_session_factory
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.ws_manager import ws_manager
from modules.notifications.service import NotificationService


async def _on_user_followed(event: DomainEvent) -> None:
    follower_id = uuid.UUID(str(event.payload["follower_id"]))
    following_id = uuid.UUID(str(event.payload["following_id"]))
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=following_id,
            actor_id=follower_id,
            notif_type="FOLLOW",
            entity_type="user",
            entity_id=follower_id,
            payload_json={"text": "đã bắt đầu theo dõi bạn"},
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
            entity_type="post",
            entity_id=post_id,
            payload_json={"text": "đã thích bài viết của bạn"},
        )


async def _on_post_commented(event: DomainEvent) -> None:
    recipient_id = uuid.UUID(str(event.payload["recipient_id"]))
    actor_id = uuid.UUID(str(event.payload["actor_id"]))
    post_id = uuid.UUID(str(event.payload["post_id"]))
    is_reply = bool(event.payload.get("is_reply"))
    async with get_session_factory()() as session:
        await NotificationService(session).create_and_push(
            recipient_id=recipient_id,
            actor_id=actor_id,
            notif_type="REPLY" if is_reply else "COMMENT",
            entity_type="post",
            entity_id=post_id,
            payload_json={
                "text": "đã trả lời bình luận của bạn"
                if is_reply
                else "đã bình luận bài viết của bạn"
            },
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
            entity_type="post",
            entity_id=post_id,
            payload_json={"text": "đã chia sẻ bài viết của bạn"},
        )


def register_notification_handlers() -> None:
    event_bus.clear()
    event_bus.subscribe("user.followed", _on_user_followed)
    event_bus.subscribe("post.liked", _on_post_liked)
    event_bus.subscribe("post.commented", _on_post_commented)
    event_bus.subscribe("post.shared", _on_post_shared)
    event_bus.subscribe("media.ready", _on_media_ready)
