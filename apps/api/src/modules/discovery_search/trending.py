import math
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from modules.discovery_search.models import TrendingSnapshot
from modules.discovery_search.schemas import (
    TrendingBundleOut,
    TrendingCreatorOut,
    TrendingTopicOut,
)
from modules.social_feed.models import Hashtag, Post, PostHashtag
from modules.social_feed.schemas import HashtagOut, PostOut
from modules.trust_safety.models import SpamEvent
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User, UserPrivacySetting, UserProfile

_WINDOW_HOURS: dict[str, int] = {
    "1h": 1,
    "6h": 6,
    "24h": 24,
    "7d": 168,
}


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


class TrendingEngine:
    """Tính xu hướng theo cửa sổ thời gian thực tế, lọc spam/bot và không tạo xu hướng giả."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)

    async def compute_trending(
        self,
        *,
        window: str = "24h",
        viewer_id: uuid.UUID | None = None,
        limit: int = 12,
        hydrate_posts_fn: Callable[[list[Post], uuid.UUID | None], Awaitable[list[PostOut]]]
        | None = None,
        persist_snapshot: bool = False,
    ) -> TrendingBundleOut:
        clean_window = window if window in _WINDOW_HOURS else "24h"
        hours = _WINDOW_HOURS[clean_window]
        now = datetime.now(UTC)
        cutoff = now - timedelta(hours=hours)

        blocked = await self._users.get_blocked_user_ids(viewer_id)
        muted = await self._users.get_muted_post_author_ids(viewer_id)
        excluded_users = blocked | muted

        # Lấy danh sách user bị gắn cờ spam gần đây để giảm trọng số chống thao túng tương tác
        spam_rows = (
            await self._session.execute(
                select(SpamEvent.user_id, func.count(SpamEvent.id))
                .where(SpamEvent.created_at >= cutoff, SpamEvent.user_id.is_not(None))
                .group_by(SpamEvent.user_id)
            )
        ).all()
        spam_counts: dict[uuid.UUID, int] = {
            uid: int(cnt) for uid, cnt in spam_rows if uid is not None
        }

        # Lấy bài viết công khai đã duyệt trong cửa sổ (fallback 7d/gần nhất nếu ít dữ liệu)
        base_stmt = (
            select(Post)
            .join(User, Post.author_id == User.id)
            .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
            .where(
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
                Post.visibility == "PUBLIC",
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
                UserPrivacySetting.is_private_account.is_(False),
            )
        )
        if excluded_users:
            base_stmt = base_stmt.where(~Post.author_id.in_(excluded_users))

        window_posts = list(
            (
                await self._session.execute(
                    base_stmt.where(Post.published_at >= cutoff)
                    .order_by(Post.published_at.desc())
                    .limit(120)
                )
            )
            .scalars()
            .all()
        )
        has_sufficient = len(window_posts) >= 3
        if not window_posts:
            window_posts = list(
                (
                    await self._session.execute(
                        base_stmt.order_by(
                            Post.engagement_score.desc(), Post.published_at.desc()
                        ).limit(60)
                    )
                )
                .scalars()
                .all()
            )

        # Tính điểm xu hướng chống thao túng theo tốc độ tương tác & phân rã thời gian
        scored_posts: list[tuple[Post, float]] = []
        creator_scores: dict[uuid.UUID, float] = {}
        seen_signatures: set[str] = set()

        for p in window_posts:
            sig = " ".join(p.caption.lower().split())[:80]
            dup_penalty = 0.4 if sig and sig in seen_signatures else 1.0
            if sig:
                seen_signatures.add(sig)

            spam_penalty = 1.0 / (1.0 + spam_counts.get(p.author_id, 0) * 0.75)
            age_h = max(0.25, (now - _as_utc(p.published_at)).total_seconds() / 3600.0)
            vel_eng = (
                p.likes_count * 2.0
                + p.comments_count * 3.0
                + p.bookmarks_count * 3.0
                + p.shares_count * 4.0
                + math.log1p(max(0, p.views_count)) * 1.5
            )
            score = ((vel_eng + 1.0) / math.pow(age_h + 1.0, 0.75)) * spam_penalty * dup_penalty
            scored_posts.append((p, round(score, 4)))
            creator_scores[p.author_id] = creator_scores.get(p.author_id, 0.0) + score

        scored_posts.sort(key=lambda item: item[1], reverse=True)
        top_posts = [p for p, _ in scored_posts[:limit]]
        top_videos = [p for p, _ in scored_posts if p.post_type == "VIDEO"][:limit]

        posts_out: list[PostOut] = []
        videos_out: list[PostOut] = []
        if hydrate_posts_fn is not None:
            posts_out = await hydrate_posts_fn(top_posts, viewer_id)
            videos_out = await hydrate_posts_fn(top_videos, viewer_id)

        # Hashtag & Topic trending trong cửa sổ thời gian
        post_score_map = {p.id: sc for p, sc in scored_posts}
        tag_stats: dict[str, tuple[Hashtag, int, float]] = {}
        if post_score_map:
            tag_rows = (
                await self._session.execute(
                    select(Hashtag, PostHashtag.post_id)
                    .join(PostHashtag, Hashtag.id == PostHashtag.hashtag_id)
                    .where(PostHashtag.post_id.in_(list(post_score_map.keys())))
                )
            ).all()
            for h, pid in tag_rows:
                prev = tag_stats.get(h.tag_normalized)
                sc = post_score_map.get(pid, 0.0)
                if prev is None:
                    tag_stats[h.tag_normalized] = (h, 1, sc)
                else:
                    tag_stats[h.tag_normalized] = (h, prev[1] + 1, prev[2] + sc)

        sorted_tags = sorted(tag_stats.values(), key=lambda x: (x[2], x[1]), reverse=True)[:limit]
        hashtags_out = [
            HashtagOut(
                tag=h.tag_normalized,
                display_tag=h.display_tag,
                posts_count=h.posts_count,
                trend_score=round(sc, 2),
            )
            for h, _, sc in sorted_tags
        ]
        if not hashtags_out:
            fallback_tags = (
                (
                    await self._session.execute(
                        select(Hashtag).order_by(Hashtag.trend_score.desc()).limit(limit)
                    )
                )
                .scalars()
                .all()
            )
            hashtags_out = [
                HashtagOut(
                    tag=t.tag_normalized,
                    display_tag=t.display_tag,
                    posts_count=t.posts_count,
                    trend_score=t.trend_score,
                )
                for t in fallback_tags
            ]

        topics_out = [
            TrendingTopicOut(
                topic=h.display_tag,
                posts_count=cnt,
                engagement_sum=round(sc, 2),
                is_trending=has_sufficient,
            )
            for h, cnt, sc in sorted_tags[:8]
        ]

        # Trending Creators
        creators_out: list[TrendingCreatorOut] = []
        top_creator_ids = [
            uid
            for uid, _ in sorted(creator_scores.items(), key=lambda kv: kv[1], reverse=True)[:limit]
        ]
        if top_creator_ids:
            u_rows = (
                await self._session.execute(
                    select(User, UserProfile)
                    .join(UserProfile, User.id == UserProfile.user_id)
                    .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
                    .where(
                        User.id.in_(top_creator_ids),
                        User.deleted_at.is_(None),
                        User.status == "ACTIVE",
                        UserPrivacySetting.allow_profile_discovery.is_(True),
                    )
                )
            ).all()
            following_ids = (
                await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
            )
            by_uid = {u.id: (u, profile) for u, profile in u_rows}
            for uid in top_creator_ids:
                if uid not in by_uid:
                    continue
                u, profile = by_uid[uid]
                creators_out.append(
                    TrendingCreatorOut(
                        id=u.id,
                        username=u.username,
                        display_name=profile.display_name,
                        creator_category=profile.creator_category,
                        avatar_url=profile.avatar_url,
                        is_verified=profile.is_verified,
                        followers_count=profile.followers_count,
                        recent_engagement=round(creator_scores.get(uid, 0.0), 2),
                        following_status="ACCEPTED" if u.id in following_ids else "NONE",
                    )
                )

        if persist_snapshot and has_sufficient:
            for h, cnt, sc in sorted_tags[:5]:
                self._session.add(
                    TrendingSnapshot(
                        id=generate_uuid7(),
                        window=clean_window,
                        entity_type="HASHTAG",
                        entity_id=h.tag_normalized,
                        title=f"#{h.display_tag}",
                        score=round(sc, 2),
                        metrics_json={"recent_posts": cnt, "total_posts": h.posts_count},
                    )
                )
            await self._session.flush()

        return TrendingBundleOut(
            window=clean_window,  # type: ignore[arg-type]
            has_sufficient_data=has_sufficient,
            label="Xu hướng nổi bật" if has_sufficient else "Phổ biến & Mới nhất",
            videos=videos_out,
            posts=posts_out,
            hashtags=hashtags_out,
            creators=creators_out,
            topics=topics_out,
        )
