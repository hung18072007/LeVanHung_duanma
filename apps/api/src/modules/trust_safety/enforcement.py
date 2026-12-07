import uuid
from datetime import UTC, datetime, timedelta

from fastapi import Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import ForbiddenError, NotFoundError
from modules.social_feed.models import Comment, Post
from modules.trust_safety.models import (
    ModerationAction,
    ModerationPolicy,
    UserSuspension,
    UserViolation,
)
from modules.trust_safety.policies import write_moderation_audit
from modules.users_auth.models import User


async def resolve_policy_id(
    session: AsyncSession, policy_code: str | None = None, category: str | None = None
) -> uuid.UUID | None:
    if policy_code:
        pid = (
            await session.execute(
                select(ModerationPolicy.id).where(ModerationPolicy.policy_code == policy_code)
            )
        ).scalar_one_or_none()
        if pid is not None:
            return pid
    if category:
        pid = (
            await session.execute(
                select(ModerationPolicy.id).where(ModerationPolicy.category == category).limit(1)
            )
        ).scalar_one_or_none()
        if pid is not None:
            return pid
    return None


async def apply_enforcement_action(
    session: AsyncSession,
    *,
    actor_id: uuid.UUID,
    actor_role: str,
    action_type: str,
    target_type: str,
    target_id: uuid.UUID,
    target_user_id: uuid.UUID | None,
    reason: str,
    report_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    policy_id: uuid.UUID | None = None,
    duration_days: int | None = None,
    duration_hours: int | None = None,
    request: Request | None = None,
) -> tuple[ModerationAction, UserViolation | None, list[DomainEvent]]:
    """Áp dụng hành động kiểm duyệt/xử phạt thống nhất cho bài viết, bình luận hoặc tài khoản."""
    now = datetime.now(UTC)
    events: list[DomainEvent] = []

    if action_type in ("SUSPEND_PERM", "SUSPEND_PERMANENT") and actor_role == "MODERATOR":
        raise ForbiddenError(
            code="ADMIN_REQUIRED",
            message="Chỉ ADMIN/SUPER_ADMIN mới được áp dụng khóa tài khoản vĩnh viễn.",
        )

    action = ModerationAction(
        id=generate_uuid7(),
        task_id=task_id,
        report_id=report_id,
        target_type=target_type,
        target_id=target_id,
        target_user_id=target_user_id,
        actor_id=actor_id,
        action_type=action_type,
        reason=reason,
        policy_id=policy_id,
        metadata_json={"duration_days": duration_days, "duration_hours": duration_hours},
    )
    session.add(action)

    resolved_owner_id = target_user_id
    if target_type == "POST":
        post = (
            await session.execute(select(Post).where(Post.id == target_id))
        ).scalar_one_or_none()
        if post is not None:
            resolved_owner_id = resolved_owner_id or post.author_id
            if action_type in ("REMOVE_CONTENT", "REMOVE_TARGET", "SUSPEND_TEMP", "SUSPEND_PERM"):
                post.moderation_status = "REMOVED"
                post.deleted_at = now
            elif action_type == "LIMIT_VISIBILITY":
                post.moderation_status = "LIMITED"
            elif action_type == "RESTORE":
                post.moderation_status = "APPROVED"
                post.deleted_at = None
    elif target_type == "COMMENT":
        comment = (
            await session.execute(select(Comment).where(Comment.id == target_id))
        ).scalar_one_or_none()
        if comment is not None:
            resolved_owner_id = resolved_owner_id or comment.author_id
            if action_type in ("REMOVE_CONTENT", "REMOVE_TARGET", "SUSPEND_TEMP", "SUSPEND_PERM"):
                comment.moderation_status = "REMOVED"
                comment.deleted_at = now
            elif action_type == "LIMIT_VISIBILITY":
                comment.moderation_status = "LIMITED"
            elif action_type == "RESTORE":
                comment.moderation_status = "APPROVED"
                comment.deleted_at = None
    elif target_type in ("USER", "PROFILE"):
        resolved_owner_id = resolved_owner_id or target_id

    level_map = {
        "WARN_USER": "WARNING",
        "LIMIT_VISIBILITY": "VISIBILITY_RESTRICTION",
        "REMOVE_CONTENT": "CONTENT_REMOVAL",
        "REMOVE_TARGET": "CONTENT_REMOVAL",
        "RESTRICT_COMMENTS": "COMMENT_RESTRICTION",
        "RESTRICT_MESSAGING": "MESSAGING_RESTRICTION",
        "SUSPEND_TEMP": "TEMPORARY_SUSPENSION",
        "SUSPEND_TEMPORARY": "TEMPORARY_SUSPENSION",
        "SUSPEND_PERM": "PERMANENT_SUSPENSION",
        "SUSPEND_PERMANENT": "PERMANENT_SUSPENSION",
    }

    violation: UserViolation | None = None
    enforcement_level = level_map.get(action_type)
    if enforcement_level and resolved_owner_id is not None:
        ends_at: datetime | None = None
        if enforcement_level == "TEMPORARY_SUSPENSION":
            days = duration_days or 7
            ends_at = now + timedelta(days=days)
        elif enforcement_level in (
            "COMMENT_RESTRICTION",
            "MESSAGING_RESTRICTION",
            "VISIBILITY_RESTRICTION",
        ):
            if duration_hours:
                ends_at = now + timedelta(hours=duration_hours)
            elif duration_days:
                ends_at = now + timedelta(days=duration_days)
            else:
                ends_at = now + timedelta(days=3)

        violation = UserViolation(
            id=generate_uuid7(),
            user_id=resolved_owner_id,
            policy_id=policy_id,
            report_id=report_id,
            action_id=action.id,
            enforcement_level=enforcement_level,
            target_type=target_type,
            target_id=target_id,
            reason=reason,
            evidence_ref=f"{target_type}:{target_id}",
            moderator_id=actor_id,
            starts_at=now,
            ends_at=ends_at,
            status="ACTIVE",
            appeal_eligible=enforcement_level != "WARNING",
        )
        session.add(violation)

        if enforcement_level in ("TEMPORARY_SUSPENSION", "PERMANENT_SUSPENSION"):
            target_user = (
                await session.execute(select(User).where(User.id == resolved_owner_id))
            ).scalar_one_or_none()
            if target_user is None:
                raise NotFoundError(
                    code="USER_NOT_FOUND", message="Không tìm thấy người dùng mục tiêu."
                )
            is_perm = enforcement_level == "PERMANENT_SUSPENSION"
            target_user.status = "BANNED" if is_perm else "SUSPENDED"
            target_user.suspended_until = None if is_perm else ends_at
            session.add(
                UserSuspension(
                    id=generate_uuid7(),
                    user_id=resolved_owner_id,
                    violation_id=violation.id,
                    suspension_type="PERMANENT" if is_perm else "TEMPORARY",
                    reason=reason,
                    moderator_id=actor_id,
                    starts_at=now,
                    ends_at=None if is_perm else ends_at,
                    status="ACTIVE",
                )
            )
            events.append(
                DomainEvent(
                    event_name="trust_safety.account_suspended",
                    payload={
                        "user_id": str(resolved_owner_id),
                        "suspension_type": "PERMANENT" if is_perm else "TEMPORARY",
                        "reason": reason,
                        "ends_at": ends_at.isoformat() if ends_at else None,
                    },
                )
            )
        elif enforcement_level in (
            "COMMENT_RESTRICTION",
            "MESSAGING_RESTRICTION",
            "VISIBILITY_RESTRICTION",
        ):
            events.append(
                DomainEvent(
                    event_name="trust_safety.account_restricted",
                    payload={
                        "user_id": str(resolved_owner_id),
                        "level": enforcement_level,
                        "reason": reason,
                    },
                )
            )
        elif enforcement_level == "CONTENT_REMOVAL":
            events.append(
                DomainEvent(
                    event_name="trust_safety.content_removed",
                    payload={
                        "user_id": str(resolved_owner_id),
                        "target_type": target_type,
                        "target_id": str(target_id),
                        "reason": reason,
                    },
                )
            )
        elif enforcement_level == "WARNING":
            events.append(
                DomainEvent(
                    event_name="trust_safety.account_restricted",
                    payload={
                        "user_id": str(resolved_owner_id),
                        "level": "WARNING",
                        "reason": reason,
                    },
                )
            )

    write_moderation_audit(
        session,
        actor_id=actor_id,
        actor_role=actor_role,
        action=f"MOD_ACTION_{action_type}",
        target_type=target_type,
        target_id=str(target_id),
        diff_json={
            "target_user_id": str(resolved_owner_id) if resolved_owner_id else None,
            "violation_id": str(violation.id) if violation else None,
        },
        reason=reason,
        request=request,
        mirror_core_audit=True,
    )
    return action, violation, events


async def restore_moderated_target(
    session: AsyncSession,
    *,
    target_type: str,
    target_id: uuid.UUID | None,
    user_id: uuid.UUID,
    violation_id: uuid.UUID | None,
    restore_target: bool,
    restore_account: bool,
) -> tuple[bool, bool]:
    """Khôi phục nội dung hoặc trạng thái tài khoản khi khiếu nại được chấp thuận."""
    did_restore_target = False
    did_restore_account = False

    if restore_target and target_id is not None:
        if target_type == "POST":
            post = (
                await session.execute(select(Post).where(Post.id == target_id))
            ).scalar_one_or_none()
            if post is not None:
                post.moderation_status = "APPROVED"
                post.deleted_at = None
                did_restore_target = True
        elif target_type == "COMMENT":
            comment = (
                await session.execute(select(Comment).where(Comment.id == target_id))
            ).scalar_one_or_none()
            if comment is not None:
                comment.moderation_status = "APPROVED"
                comment.deleted_at = None
                did_restore_target = True

    if violation_id is not None:
        viol = (
            await session.execute(select(UserViolation).where(UserViolation.id == violation_id))
        ).scalar_one_or_none()
        if viol is not None:
            viol.status = "OVERTURNED"

    if restore_account:
        susps = (
            (
                await session.execute(
                    select(UserSuspension).where(
                        UserSuspension.user_id == user_id,
                        UserSuspension.status == "ACTIVE",
                    )
                )
            )
            .scalars()
            .all()
        )
        now = datetime.now(UTC)
        for s in susps:
            s.status = "LIFTED"
            s.lifted_at = now
            s.lift_reason = "Khôi phục sau khi chấp thuận khiếu nại"
        user = (await session.execute(select(User).where(User.id == user_id))).scalar_one_or_none()
        if user is not None and user.status in ("SUSPENDED", "BANNED"):
            user.status = "ACTIVE"
            user.suspended_until = None
            did_restore_account = True

    return did_restore_target, did_restore_account


async def publish_events(events: list[DomainEvent]) -> None:
    from modules.discovery_search.cache import search_cache

    await search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "trending:")
    for ev in events:
        await event_bus.publish(ev)
