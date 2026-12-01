import uuid
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.social_feed.models import Hashtag, Post


@dataclass(frozen=True, slots=True)
class UserContentAnalytics:
    total_posts: int
    total_views: int
    total_likes: int
    total_comments: int
    total_shares: int
    top_caption: str | None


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
        return [str(r) for r in rows]
