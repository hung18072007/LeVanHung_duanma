import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.social_feed.models import Hashtag, Post, WatchEvent


@dataclass(frozen=True, slots=True)
class UserContentAnalytics:
    total_posts: int
    total_views: int
    total_likes: int
    total_comments: int
    total_shares: int
    top_caption: str | None


@dataclass(frozen=True, slots=True)
class DailyCreatorActivity:
    stat_date: date
    valid_views: int
    watch_time_seconds: int
    likes_count: int
    comments_count: int
    shares_count: int


@dataclass(frozen=True, slots=True)
class TopCreatorPostSummary:
    id: uuid.UUID
    caption: str
    post_type: str
    is_sponsored: bool
    views_count: int
    likes_count: int
    comments_count: int
    shares_count: int


class SocialFeedFacade:
    """Public internal interface của social_feed cho ai_studio và creator_economy."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_user_content_analytics(self, user_id: uuid.UUID) -> UserContentAnalytics:
        agg = (
            await self._session.execute(
                select(
                    func.count(Post.id),
                    func.coalesce(func.sum(Post.views_count), 0),
                    func.coalesce(func.sum(Post.likes_count), 0),
                    func.coalesce(func.sum(Post.comments_count), 0),
                    func.coalesce(func.sum(Post.shares_count), 0),
                ).where(Post.author_id == user_id, Post.deleted_at.is_(None))
            )
        ).one()
        top_post = (
            await self._session.execute(
                select(Post.caption)
                .where(Post.author_id == user_id, Post.deleted_at.is_(None))
                .order_by(Post.views_count.desc(), Post.likes_count.desc())
                .limit(1)
            )
        ).scalar_one_or_none()
        return UserContentAnalytics(
            total_posts=int(agg[0]),
            total_views=int(agg[1]),
            total_likes=int(agg[2]),
            total_comments=int(agg[3]),
            total_shares=int(agg[4]),
            top_caption=top_post,
        )

    async def get_trending_tag_names(self, limit: int = 10) -> list[str]:
        rows = (
            (
                await self._session.execute(
                    select(Hashtag.display_tag).order_by(Hashtag.trend_score.desc()).limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return list(rows)

    async def is_post_author(self, post_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        found = (
            await self._session.execute(
                select(Post.id).where(
                    Post.id == post_id, Post.author_id == user_id, Post.deleted_at.is_(None)
                )
            )
        ).scalar_one_or_none()
        return found is not None

    async def get_top_creator_posts(
        self, creator_id: uuid.UUID, limit: int = 5
    ) -> list[TopCreatorPostSummary]:
        rows = (
            (
                await self._session.execute(
                    select(Post)
                    .where(Post.author_id == creator_id, Post.deleted_at.is_(None))
                    .order_by(Post.views_count.desc(), Post.likes_count.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            TopCreatorPostSummary(
                id=p.id,
                caption=p.caption,
                post_type=p.post_type,
                is_sponsored=bool(p.is_sponsored),
                views_count=int(p.views_count),
                likes_count=int(p.likes_count),
                comments_count=int(p.comments_count),
                shares_count=int(p.shares_count),
            )
            for p in rows
        ]

    async def get_creator_daily_rollup(
        self, creator_id: uuid.UUID, since_dt: datetime
    ) -> dict[date, DailyCreatorActivity]:
        """Tổng hợp view hợp lệ (>= 3000ms & khử trùng lặp viewer/ngày) và tương tác theo ngày."""
        posts = (
            (
                await self._session.execute(
                    select(Post).where(Post.author_id == creator_id, Post.deleted_at.is_(None))
                )
            )
            .scalars()
            .all()
        )
        if not posts:
            return {}

        post_ids = [p.id for p in posts]
        watch_rows = (
            (
                await self._session.execute(
                    select(WatchEvent).where(
                        WatchEvent.post_id.in_(post_ids),
                        WatchEvent.watched_at >= since_dt,
                        WatchEvent.watch_duration_ms >= 3000,
                    )
                )
            )
            .scalars()
            .all()
        )

        daily_buckets: dict[date, dict[str, int]] = {}
        seen_viewers: set[tuple[date, uuid.UUID, str]] = set()

        def _ensure_bucket(d: date) -> dict[str, int]:
            if d not in daily_buckets:
                daily_buckets[d] = {
                    "views": 0,
                    "watch_ms": 0,
                    "likes": 0,
                    "comments": 0,
                    "shares": 0,
                }
            return daily_buckets[d]

        for ev in watch_rows:
            ts = (
                ev.watched_at.replace(tzinfo=UTC)
                if ev.watched_at.tzinfo is None
                else ev.watched_at.astimezone(UTC)
            )
            d = ts.date()
            viewer_key = str(ev.user_id or ev.session_anon_id or ev.id)
            dedup_key = (d, ev.post_id, viewer_key)
            bucket = _ensure_bucket(d)
            if dedup_key not in seen_viewers:
                seen_viewers.add(dedup_key)
                bucket["views"] += 1
            bucket["watch_ms"] += max(0, int(ev.watch_duration_ms))

        for p in posts:
            pub = (
                p.published_at.replace(tzinfo=UTC)
                if p.published_at.tzinfo is None
                else p.published_at.astimezone(UTC)
            )
            if pub >= since_dt:
                bucket = _ensure_bucket(pub.date())
                bucket["likes"] += int(p.likes_count)
                bucket["comments"] += int(p.comments_count)
                bucket["shares"] += int(p.shares_count)

        return {
            d: DailyCreatorActivity(
                stat_date=d,
                valid_views=vals["views"],
                watch_time_seconds=vals["watch_ms"] // 1000,
                likes_count=vals["likes"],
                comments_count=vals["comments"],
                shares_count=vals["shares"],
            )
            for d, vals in daily_buckets.items()
        }
