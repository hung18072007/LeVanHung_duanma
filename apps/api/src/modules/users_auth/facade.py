import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.trust_safety.models import UserMute, UserRestriction
from modules.users_auth.models import (
    User,
    UserBlock,
    UserFollow,
    UserPrivacySetting,
    UserProfile,
)


@dataclass(frozen=True, slots=True)
class AuthorSummary:
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None
    is_verified: bool


class UsersFacade:
    """Public internal interface của module users_auth cho các module khác gọi."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_blocked_user_ids(self, viewer_id: uuid.UUID | None) -> set[uuid.UUID]:
        if viewer_id is None:
            return set()
        stmt = select(UserBlock).where(
            or_(UserBlock.blocker_id == viewer_id, UserBlock.blocked_id == viewer_id)
        )
        rows = (await self._session.execute(stmt)).scalars().all()
        blocked: set[uuid.UUID] = set()
        for row in rows:
            blocked.add(row.blocked_id if row.blocker_id == viewer_id else row.blocker_id)
        return blocked

    async def is_blocked_pair(self, user_a: uuid.UUID | None, user_b: uuid.UUID) -> bool:
        if user_a is None or user_a == user_b:
            return False
        stmt = select(UserBlock).where(
            or_(
                (UserBlock.blocker_id == user_a) & (UserBlock.blocked_id == user_b),
                (UserBlock.blocker_id == user_b) & (UserBlock.blocked_id == user_a),
            )
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def get_following_ids(self, viewer_id: uuid.UUID) -> set[uuid.UUID]:
        stmt = select(UserFollow.following_id).where(
            UserFollow.follower_id == viewer_id,
            UserFollow.status == "ACCEPTED",
        )
        return set((await self._session.execute(stmt)).scalars().all())

    async def is_following(self, follower_id: uuid.UUID, following_id: uuid.UUID) -> bool:
        stmt = select(UserFollow.status).where(
            UserFollow.follower_id == follower_id,
            UserFollow.following_id == following_id,
            UserFollow.status == "ACCEPTED",
        )
        return (await self._session.execute(stmt)).scalar_one_or_none() is not None

    async def get_author_summaries(
        self, user_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, AuthorSummary]:
        if not user_ids:
            return {}
        unique_ids = list(set(user_ids))
        stmt = (
            select(User, UserProfile)
            .join(UserProfile, User.id == UserProfile.user_id)
            .where(User.id.in_(unique_ids), User.deleted_at.is_(None))
        )
        rows = (await self._session.execute(stmt)).all()
        return {
            user.id: AuthorSummary(
                id=user.id,
                username=user.username,
                display_name=profile.display_name,
                avatar_url=profile.avatar_url,
                is_verified=profile.is_verified,
            )
            for user, profile in rows
        }

    async def can_view_author_posts(
        self, viewer_id: uuid.UUID | None, author_id: uuid.UUID
    ) -> bool:
        if viewer_id == author_id:
            return True
        if await self.is_blocked_pair(viewer_id, author_id):
            return False
        user = (
            await self._session.execute(
                select(User).where(User.id == author_id, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if user is None or user.status != "ACTIVE":
            return False

        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == author_id)
            )
        ).scalar_one_or_none()
        if privacy is not None and privacy.is_private_account:
            if viewer_id is None:
                return False
            return await self.is_following(viewer_id, author_id)
        return True

    async def _check_audience_rule(
        self, actor_id: uuid.UUID, target_id: uuid.UUID, rule: str
    ) -> bool:
        norm = (rule or "EVERYONE").upper()
        if norm == "EVERYONE":
            return True
        if norm in ("NO_ONE", "NOBODY"):
            return False
        if norm == "FOLLOWERS":
            return await self.is_following(actor_id, target_id)
        if norm == "FOLLOWING":
            # Người được mục tiêu theo dõi (target follows actor)
            return await self.is_following(target_id, actor_id)
        if norm == "MUTUAL":
            return await self.is_following(actor_id, target_id) and await self.is_following(
                target_id, actor_id
            )
        return False

    async def can_comment_on_author(self, viewer_id: uuid.UUID, author_id: uuid.UUID) -> bool:
        if viewer_id == author_id:
            return True
        if await self.is_blocked_pair(viewer_id, author_id):
            return False
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == author_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return True
        return await self._check_audience_rule(viewer_id, author_id, privacy.who_can_comment)

    async def get_privacy_flags(self, user_id: uuid.UUID) -> tuple[bool, bool]:
        """Trả về (is_private_account, show_liked_posts)."""
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return False, True
        return privacy.is_private_account, privacy.show_liked_posts

    async def adjust_posts_count(self, user_id: uuid.UUID, delta: int) -> None:
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        ).scalar_one_or_none()
        if profile is not None:
            profile.posts_count = max(0, profile.posts_count + delta)

    async def adjust_likes_received(self, user_id: uuid.UUID, delta: int) -> None:
        profile = (
            await self._session.execute(select(UserProfile).where(UserProfile.user_id == user_id))
        ).scalar_one_or_none()
        if profile is not None:
            profile.likes_received_count = max(0, profile.likes_received_count + delta)

    async def can_message_user(self, sender_id: uuid.UUID, recipient_id: uuid.UUID) -> bool:
        if sender_id == recipient_id:
            return True
        if await self.is_blocked_pair(sender_id, recipient_id):
            return False
        if await self.is_restricted_for(recipient_id, sender_id, "messages"):
            return False
        recipient = (
            await self._session.execute(
                select(User).where(
                    User.id == recipient_id, User.deleted_at.is_(None), User.status == "ACTIVE"
                )
            )
        ).scalar_one_or_none()
        if recipient is None:
            return False
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == recipient_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return True
        return await self._check_audience_rule(sender_id, recipient_id, privacy.who_can_message)

    async def can_mention_user(self, actor_id: uuid.UUID, target_id: uuid.UUID) -> bool:
        if actor_id == target_id:
            return True
        if await self.is_blocked_pair(actor_id, target_id):
            return False
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == target_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return True
        return await self._check_audience_rule(actor_id, target_id, privacy.who_can_mention)

    async def can_tag_user(self, actor_id: uuid.UUID, target_id: uuid.UUID) -> bool:
        if actor_id == target_id:
            return True
        if await self.is_blocked_pair(actor_id, target_id):
            return False
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == target_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return True
        return await self._check_audience_rule(actor_id, target_id, privacy.who_can_tag)

    async def can_add_to_group(self, actor_id: uuid.UUID, target_id: uuid.UUID) -> bool:
        if actor_id == target_id:
            return True
        if await self.is_blocked_pair(actor_id, target_id):
            return False
        if await self.is_restricted_for(target_id, actor_id, "messages"):
            return False
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == target_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return True
        return await self._check_audience_rule(actor_id, target_id, privacy.who_can_add_to_group)

    async def can_view_follow_list(
        self, viewer_id: uuid.UUID | None, target_id: uuid.UUID, *, kind: str
    ) -> bool:
        if viewer_id == target_id:
            return True
        if not await self.can_view_author_posts(viewer_id, target_id):
            return False
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == target_id)
            )
        ).scalar_one_or_none()
        if privacy is None:
            return True
        return bool(
            privacy.show_followers_list if kind == "followers" else privacy.show_following_list
        )

    async def get_non_discoverable_user_ids(self) -> set[uuid.UUID]:
        rows = (
            (
                await self._session.execute(
                    select(UserPrivacySetting.user_id).where(
                        UserPrivacySetting.allow_profile_discovery.is_(False)
                    )
                )
            )
            .scalars()
            .all()
        )
        return set(rows)

    async def get_show_online_map(self, user_ids: list[uuid.UUID]) -> dict[uuid.UUID, bool]:
        if not user_ids:
            return {}
        rows = (
            (
                await self._session.execute(
                    select(UserPrivacySetting).where(
                        UserPrivacySetting.user_id.in_(list(set(user_ids)))
                    )
                )
            )
            .scalars()
            .all()
        )
        return {r.user_id: r.show_online_status for r in rows}

    async def get_ai_memory_allowed(self, user_id: uuid.UUID) -> bool:
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
            )
        ).scalar_one_or_none()
        return True if privacy is None else bool(privacy.allow_ai_memory)

    async def user_exists(self, user_id: uuid.UUID) -> bool:
        found = (
            await self._session.execute(
                select(User.id).where(
                    User.id == user_id, User.deleted_at.is_(None), User.status == "ACTIVE"
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def get_daily_new_followers(
        self, creator_id: uuid.UUID, since_dt: datetime
    ) -> dict[date, int]:
        rows = (
            (
                await self._session.execute(
                    select(UserFollow.created_at).where(
                        UserFollow.following_id == creator_id,
                        UserFollow.status == "ACCEPTED",
                        UserFollow.created_at >= since_dt,
                    )
                )
            )
            .scalars()
            .all()
        )
        counts: dict[date, int] = {}
        for ts in rows:
            utc_ts = ts.replace(tzinfo=UTC) if ts.tzinfo is None else ts.astimezone(UTC)
            d = utc_ts.date()
            counts[d] = counts.get(d, 0) + 1
        return {d: counts[d] for d in sorted(counts)}

    async def get_personalized_feed_allowed(self, user_id: uuid.UUID) -> bool:
        privacy = (
            await self._session.execute(
                select(UserPrivacySetting).where(UserPrivacySetting.user_id == user_id)
            )
        ).scalar_one_or_none()
        return True if privacy is None else bool(privacy.allow_personalized_feed)

    async def get_muted_post_author_ids(self, viewer_id: uuid.UUID | None) -> set[uuid.UUID]:
        if viewer_id is None:
            return set()
        rows = (
            (
                await self._session.execute(
                    select(UserMute.muted_id).where(
                        UserMute.muter_id == viewer_id,
                        UserMute.mute_posts.is_(True),
                    )
                )
            )
            .scalars()
            .all()
        )
        return set(rows)

    async def is_notification_muted(self, recipient_id: uuid.UUID, actor_id: uuid.UUID) -> bool:
        row = (
            await self._session.execute(
                select(UserMute.mute_notifications).where(
                    UserMute.muter_id == recipient_id,
                    UserMute.muted_id == actor_id,
                    UserMute.mute_notifications.is_(True),
                )
            )
        ).scalar_one_or_none()
        return row is not None

    async def is_restricted_for(
        self, owner_id: uuid.UUID, actor_id: uuid.UUID | None, scope: str = "comments"
    ) -> bool:
        if actor_id is None or owner_id == actor_id:
            return False
        row = (
            await self._session.execute(
                select(UserRestriction).where(
                    UserRestriction.restricter_id == owner_id,
                    UserRestriction.restricted_id == actor_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            return False
        if scope == "comments":
            return bool(row.restrict_comments)
        if scope == "messages":
            return bool(row.restrict_messages)
        return bool(row.restrict_interactions)

    async def get_safety_flags(
        self, viewer_id: uuid.UUID | None, target_id: uuid.UUID
    ) -> tuple[bool, bool]:
        if viewer_id is None or viewer_id == target_id:
            return False, False
        muted = (
            await self._session.execute(
                select(UserMute.muted_id).where(
                    UserMute.muter_id == viewer_id, UserMute.muted_id == target_id
                )
            )
        ).scalar_one_or_none()
        restricted = (
            await self._session.execute(
                select(UserRestriction.restricted_id).where(
                    UserRestriction.restricter_id == viewer_id,
                    UserRestriction.restricted_id == target_id,
                )
            )
        ).scalar_one_or_none()
        return muted is not None, restricted is not None
