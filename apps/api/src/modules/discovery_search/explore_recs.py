import contextlib
import math
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.exceptions import NotFoundError
from modules.discovery_search.cache import search_cache
from modules.discovery_search.models import (
    RecommendationFeedback,
    RecommendationImpression,
    SearchHistory,
    SearchQueryStat,
    TrendingSnapshot,
    UserFollowedHashtag,
    UserInterestSetting,
)
from modules.discovery_search.schemas import (
    ExploreFeedOut,
    RecommendationFeedbackRequest,
    SearchAnalyticsSummaryOut,
    TrendingBundleOut,
    TrendingCreatorOut,
    TrendingTopicOut,
    UpdateUserInterestsRequest,
    UserInterestsOut,
)
from modules.discovery_search.service import _decode_offset_cursor, _encode_offset_cursor
from modules.discovery_search.trending import TrendingEngine
from modules.recommendations.embedder import cosine_similarity, embed_text
from modules.recommendations.models import PostEmbedding, UserInterestProfile
from modules.social_feed.models import Hashtag, Post, PostHashtag
from modules.social_feed.schemas import PostOut
from modules.social_feed.service import SocialFeedService
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User, UserPrivacySetting, UserProfile


class ExploreRecommendationService:
    """Smart Discovery (/explore), Diversity Recommendations & Analytics."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)
        self._feed = SocialFeedService(session)

    async def get_or_create_interests(self, user_id: uuid.UUID) -> UserInterestSetting:
        row = (
            await self._session.execute(
                select(UserInterestSetting).where(UserInterestSetting.user_id == user_id)
            )
        ).scalar_one_or_none()
        if row is None:
            row = UserInterestSetting(
                user_id=user_id,
                preferred_topics_json=[],
                hidden_topics_json=[],
                hidden_post_ids_json=[],
                hidden_creator_ids_json=[],
                language_preference="vi",
            )
            self._session.add(row)
            await self._session.flush()
        return row

    async def get_interests_out(self, user_id: uuid.UUID) -> UserInterestsOut:
        row = await self.get_or_create_interests(user_id)
        await self._session.commit()
        return UserInterestsOut(
            preferred_topics=list(row.preferred_topics_json or []),
            hidden_topics=list(row.hidden_topics_json or []),
            hidden_post_ids=list(row.hidden_post_ids_json or []),
            hidden_creator_ids=list(row.hidden_creator_ids_json or []),
            language_preference=row.language_preference,
        )

    async def update_interests(
        self, user_id: uuid.UUID, payload: UpdateUserInterestsRequest
    ) -> UserInterestsOut:
        row = await self.get_or_create_interests(user_id)
        if payload.reset:
            row.preferred_topics_json = []
            row.hidden_topics_json = []
            row.hidden_post_ids_json = []
            row.hidden_creator_ids_json = []
            row.language_preference = "vi"
        else:
            if payload.preferred_topics is not None:
                row.preferred_topics_json = list(
                    dict.fromkeys(
                        t.strip().lstrip("#").lower() for t in payload.preferred_topics if t.strip()
                    )
                )
            if payload.hidden_topics is not None:
                row.hidden_topics_json = list(
                    dict.fromkeys(
                        t.strip().lstrip("#").lower() for t in payload.hidden_topics if t.strip()
                    )
                )
            if payload.language_preference:
                row.language_preference = payload.language_preference.strip()[:15]

        await self._session.commit()
        await search_cache.invalidate_prefixes(f"explore:u:{user_id}:", f"recs:u:{user_id}:")
        return await self.get_interests_out(user_id)

    async def submit_feedback(
        self,
        user_id: uuid.UUID,
        post_id: uuid.UUID,
        payload: RecommendationFeedbackRequest,
    ) -> UserInterestsOut:
        post = (
            await self._session.execute(
                select(Post).where(Post.id == post_id, Post.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if post is None:
            raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài viết.")

        self._session.add(
            RecommendationFeedback(
                id=generate_uuid7(),
                user_id=user_id,
                post_id=post_id,
                feedback_type=payload.feedback_type,
                topic=payload.topic.strip().lstrip("#").lower() if payload.topic else None,
                reason=payload.reason,
            )
        )
        row = await self.get_or_create_interests(user_id)

        if payload.feedback_type in ("NOT_INTERESTED", "HIDE"):
            hidden_posts = list(row.hidden_post_ids_json or [])
            if str(post_id) not in hidden_posts:
                hidden_posts.append(str(post_id))
            row.hidden_post_ids_json = hidden_posts[-200:]

        if payload.feedback_type == "HIDE_TOPIC":
            topic_clean = (payload.topic or "").strip().lstrip("#").lower()
            if not topic_clean:
                # Tự suy ra hashtag đầu tiên của bài viết nếu user không truyền topic cụ thể
                tag_norm = (
                    await self._session.execute(
                        select(Hashtag.tag_normalized)
                        .join(PostHashtag, Hashtag.id == PostHashtag.hashtag_id)
                        .where(PostHashtag.post_id == post_id)
                        .limit(1)
                    )
                ).scalar_one_or_none()
                if tag_norm:
                    topic_clean = tag_norm
            if topic_clean:
                hidden_topics = list(row.hidden_topics_json or [])
                if topic_clean not in hidden_topics:
                    hidden_topics.append(topic_clean)
                row.hidden_topics_json = hidden_topics

        if payload.feedback_type == "MORE_LIKE_THIS":
            tag_norms = list(
                (
                    await self._session.execute(
                        select(Hashtag.tag_normalized)
                        .join(PostHashtag, Hashtag.id == PostHashtag.hashtag_id)
                        .where(PostHashtag.post_id == post_id)
                        .limit(3)
                    )
                )
                .scalars()
                .all()
            )
            prefs = list(row.preferred_topics_json or [])
            for tn in tag_norms:
                if tn not in prefs:
                    prefs.append(tn)
            row.preferred_topics_json = prefs[:25]

        await self._session.commit()
        await search_cache.invalidate_prefixes(f"explore:u:{user_id}:", f"recs:u:{user_id}:")
        return await self.get_interests_out(user_id)

    async def get_trending(
        self, *, window: str = "24h", viewer_id: uuid.UUID | None = None, limit: int = 12
    ) -> TrendingBundleOut:
        scope = f"u:{viewer_id}" if viewer_id else "anon"
        cache_key = f"trending:{scope}:{window}:{limit}"
        cached = await search_cache.get_json(cache_key)
        if cached is not None:
            return TrendingBundleOut(**cached)

        bundle = await TrendingEngine(self._session).compute_trending(
            window=window,
            viewer_id=viewer_id,
            limit=limit,
            hydrate_posts_fn=self._feed._hydrate_posts,
            persist_snapshot=False,
        )
        await search_cache.set_json(cache_key, bundle.model_dump(mode="json"), ttl_seconds=30)
        return bundle

    async def get_recommended_posts(
        self,
        *,
        viewer_id: uuid.UUID | None,
        post_type: str | None = None,
        cursor: str | None = None,
        limit: int = 16,
    ) -> tuple[list[PostOut], str | None, bool]:
        offset = _decode_offset_cursor(cursor)
        blocked = await self._users.get_blocked_user_ids(viewer_id)
        muted = await self._users.get_muted_post_author_ids(viewer_id)
        excluded_users = blocked | muted
        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )

        hidden_posts: set[uuid.UUID] = set()
        hidden_creators: set[uuid.UUID] = set()
        hidden_topics: set[str] = set()
        preferred_topics: set[str] = set()
        followed_hashtags: set[str] = set()
        search_terms: list[str] = []
        user_vec: list[float] = []

        if viewer_id is not None:
            iset = await self.get_or_create_interests(viewer_id)
            for pid_str in iset.hidden_post_ids_json or []:
                with contextlib.suppress(ValueError):
                    hidden_posts.add(uuid.UUID(str(pid_str)))
            for cid_str in iset.hidden_creator_ids_json or []:
                with contextlib.suppress(ValueError):
                    hidden_creators.add(uuid.UUID(str(cid_str)))
            hidden_topics = {str(t).lower() for t in (iset.hidden_topics_json or [])}
            preferred_topics = {str(t).lower() for t in (iset.preferred_topics_json or [])}

            fh_rows = (
                (
                    await self._session.execute(
                        select(Hashtag.tag_normalized)
                        .join(UserFollowedHashtag, Hashtag.id == UserFollowedHashtag.hashtag_id)
                        .where(UserFollowedHashtag.user_id == viewer_id)
                    )
                )
                .scalars()
                .all()
            )
            followed_hashtags = set(fh_rows)

            sh_rows = (
                (
                    await self._session.execute(
                        select(SearchHistory.query_text)
                        .where(SearchHistory.user_id == viewer_id)
                        .order_by(SearchHistory.created_at.desc())
                        .limit(5)
                    )
                )
                .scalars()
                .all()
            )
            search_terms = list(sh_rows)

            if await self._users.get_personalized_feed_allowed(viewer_id):
                prof = (
                    await self._session.execute(
                        select(UserInterestProfile).where(UserInterestProfile.user_id == viewer_id)
                    )
                ).scalar_one_or_none()
                if prof is not None and prof.vector_json:
                    user_vec = list(prof.vector_json)

        excluded_authors = excluded_users | hidden_creators
        stmt = (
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
            )
        )
        if excluded_authors:
            stmt = stmt.where(~Post.author_id.in_(excluded_authors))
        if hidden_posts:
            stmt = stmt.where(~Post.id.in_(hidden_posts))
        if viewer_id is not None:
            allowed = list(following_ids | {viewer_id})
            stmt = stmt.where(
                or_(
                    UserPrivacySetting.is_private_account.is_(False),
                    Post.author_id.in_(allowed),
                )
            )
        else:
            stmt = stmt.where(UserPrivacySetting.is_private_account.is_(False))
        if post_type in ("VIDEO", "IMAGE", "TEXT", "MIXED"):
            stmt = stmt.where(Post.post_type == post_type)

        candidates = list(
            (await self._session.execute(stmt.order_by(Post.published_at.desc()).limit(150)))
            .scalars()
            .all()
        )
        if not candidates:
            await self._session.commit()
            return [], None, False

        cand_ids = [p.id for p in candidates]
        tag_rows = (
            await self._session.execute(
                select(PostHashtag.post_id, Hashtag.tag_normalized)
                .join(Hashtag, PostHashtag.hashtag_id == Hashtag.id)
                .where(PostHashtag.post_id.in_(cand_ids))
            )
        ).all()
        tags_map: dict[uuid.UUID, list[str]] = {}
        for pid, norm in tag_rows:
            tags_map.setdefault(pid, []).append(norm)

        emb_rows = (
            (
                await self._session.execute(
                    select(PostEmbedding).where(PostEmbedding.post_id.in_(cand_ids))
                )
            )
            .scalars()
            .all()
        )
        emb_map = {e.post_id: list(e.vector_json) for e in emb_rows}

        # Đếm impression gần đây để tránh lặp nội dung đã xem quá nhiều
        seen_impr: dict[uuid.UUID, int] = {}
        if viewer_id is not None:
            since_24h = datetime.now(UTC) - timedelta(hours=24)
            impr_rows = (
                await self._session.execute(
                    select(
                        RecommendationImpression.post_id, func.count(RecommendationImpression.id)
                    )
                    .where(
                        RecommendationImpression.user_id == viewer_id,
                        RecommendationImpression.created_at >= since_24h,
                    )
                    .group_by(RecommendationImpression.post_id)
                )
            ).all()
            seen_impr = {pid: int(cnt) for pid, cnt in impr_rows}

        search_vec = embed_text(" ".join(search_terms)) if search_terms else []
        now = datetime.now(UTC)
        scored: list[tuple[Post, float, list[str]]] = []
        for p in candidates:
            p_tags = tags_map.get(p.id, [])
            if hidden_topics and any(t in hidden_topics for t in p_tags):
                continue

            age_h = max(
                0.25,
                (
                    now
                    - (
                        p.published_at
                        if p.published_at.tzinfo
                        else p.published_at.replace(tzinfo=UTC)
                    )
                ).total_seconds()
                / 3600.0,
            )
            recency = 1.0 / (1.0 + age_h / 48.0)
            pop = min(1.0, math.log1p(max(0.0, float(p.engagement_score))) / 7.5)
            follow_aff = 1.0 if p.author_id in following_ids else 0.0
            topic_aff = (
                1.0 if any(t in preferred_topics or t in followed_hashtags for t in p_tags) else 0.0
            )

            p_vec = emb_map.get(p.id) or embed_text(p.caption, post_type=p.post_type)
            vec_sim = max(0.0, cosine_similarity(user_vec, p_vec)) if user_vec else 0.0
            q_sim = max(0.0, cosine_similarity(search_vec, p_vec)) if search_vec else 0.0

            repeat_penalty = max(0.25, 1.0 - seen_impr.get(p.id, 0) * 0.25)
            total_sc = (
                0.30 * pop
                + 0.22 * recency
                + 0.16 * follow_aff
                + 0.16 * topic_aff
                + 0.10 * vec_sim
                + 0.06 * q_sim
            ) * repeat_penalty
            scored.append((p, round(total_sc, 4), p_tags))

        scored.sort(key=lambda x: x[1], reverse=True)

        # Diversity caps: tối đa 2 bài/creator và 3 bài/primary hashtag trong danh sách chính
        diversified: list[tuple[Post, float]] = []
        deferred: list[tuple[Post, float]] = []
        creator_counts: dict[uuid.UUID, int] = {}
        tag_counts: dict[str, int] = {}
        for p, sc, p_tags in scored:
            primary_tag = p_tags[0] if p_tags else ""
            c_cnt = creator_counts.get(p.author_id, 0)
            t_cnt = tag_counts.get(primary_tag, 0) if primary_tag else 0
            if c_cnt < 2 and (not primary_tag or t_cnt < 3):
                diversified.append((p, sc))
                creator_counts[p.author_id] = c_cnt + 1
                if primary_tag:
                    tag_counts[primary_tag] = t_cnt + 1
            else:
                deferred.append((p, sc))

        ordered = diversified + deferred
        sliced = ordered[offset : offset + limit + 1]
        has_more = len(sliced) > limit
        page = sliced[:limit]
        next_cursor = _encode_offset_cursor(offset + limit) if has_more else None

        if viewer_id is not None and page:
            for p, sc in page[:8]:
                self._session.add(
                    RecommendationImpression(
                        id=generate_uuid7(),
                        user_id=viewer_id,
                        post_id=p.id,
                        source="EXPLORE_RECOMMENDED",
                        score=sc,
                    )
                )
        await self._session.commit()

        hydrated = await self._feed._hydrate_posts([p for p, _ in page], viewer_id)
        return hydrated, next_cursor, has_more

    async def get_explore_creators(
        self, *, viewer_id: uuid.UUID | None, limit: int = 12
    ) -> list[TrendingCreatorOut]:
        blocked = await self._users.get_blocked_user_ids(viewer_id)
        muted = await self._users.get_muted_post_author_ids(viewer_id)
        excluded = blocked | muted
        if viewer_id is not None:
            excluded.add(viewer_id)

        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )
        stmt = (
            select(User, UserProfile)
            .join(UserProfile, User.id == UserProfile.user_id)
            .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
            .where(
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
                UserPrivacySetting.allow_profile_discovery.is_(True),
            )
            .order_by(
                UserProfile.is_verified.desc(),
                UserProfile.followers_count.desc(),
                User.created_at.desc(),
            )
            .limit(limit + len(excluded))
        )
        if excluded:
            stmt = stmt.where(~User.id.in_(excluded))
        rows = (await self._session.execute(stmt)).all()
        return [
            TrendingCreatorOut(
                id=u.id,
                username=u.username,
                display_name=p.display_name,
                creator_category=p.creator_category,
                avatar_url=p.avatar_url,
                is_verified=p.is_verified,
                followers_count=p.followers_count,
                recent_engagement=float(p.likes_received_count),
                following_status="ACCEPTED" if u.id in following_ids else "NONE",
            )
            for u, p in rows[:limit]
        ]

    async def get_explore_bundle(
        self,
        *,
        viewer_id: uuid.UUID | None,
        window: str = "24h",
        cursor: str | None = None,
        limit: int = 12,
    ) -> ExploreFeedOut:
        trending = await self.get_trending(window=window, viewer_id=viewer_id, limit=limit)
        rec_posts, next_cursor, has_more = await self.get_recommended_posts(
            viewer_id=viewer_id, cursor=cursor, limit=limit
        )
        rec_videos = [p for p in rec_posts if p.post_type == "VIDEO"]
        if not rec_videos:
            rec_videos, _, _ = await self.get_recommended_posts(
                viewer_id=viewer_id, post_type="VIDEO", limit=limit
            )

        popular_creators = trending.creators or await self.get_explore_creators(
            viewer_id=viewer_id, limit=limit
        )
        suggested_accounts = await self.get_explore_creators(viewer_id=viewer_id, limit=limit)

        topics_for_you: list[TrendingTopicOut] = list(trending.topics)
        if viewer_id is not None:
            iset = await self.get_or_create_interests(viewer_id)
            for t in iset.preferred_topics_json or []:
                norm = str(t).lower()
                if not any(existing.topic.lower() == norm for existing in topics_for_you):
                    topics_for_you.insert(
                        0,
                        TrendingTopicOut(
                            topic=norm, posts_count=0, engagement_sum=0.0, is_trending=False
                        ),
                    )
            await self._session.commit()

        return ExploreFeedOut(
            trending_videos=trending.videos,
            trending_hashtags=trending.hashtags,
            popular_creators=popular_creators,
            recommended_videos=rec_videos,
            recommended_posts=rec_posts,
            suggested_accounts=suggested_accounts,
            topics_for_you=topics_for_you[:10],
            recently_popular=trending.posts,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get_admin_search_analytics(self) -> SearchAnalyticsSummaryOut:
        rows = (
            (
                await self._session.execute(
                    select(SearchQueryStat).order_by(SearchQueryStat.total_count.desc()).limit(100)
                )
            )
            .scalars()
            .all()
        )
        total_searches = sum(r.total_count for r in rows)
        total_clicks = sum(r.click_count for r in rows)
        avg_lat = (
            round(sum(r.avg_latency_ms * r.total_count for r in rows) / total_searches, 2)
            if total_searches > 0
            else 0.0
        )
        ctr = round(total_clicks / total_searches, 4) if total_searches > 0 else 0.0
        zero_res = [
            {
                "query": r.display_query,
                "zero_result_count": r.zero_result_count,
                "total_count": r.total_count,
            }
            for r in sorted(rows, key=lambda x: x.zero_result_count, reverse=True)
            if r.zero_result_count > 0
        ][:10]
        popular = [
            {
                "query": r.display_query,
                "total_count": r.total_count,
                "click_count": r.click_count,
                "autocomplete_count": r.autocomplete_count,
            }
            for r in rows[:10]
        ]
        snap_cnt = int(
            (await self._session.execute(select(func.count(TrendingSnapshot.id)))).scalar_one()
        )
        return SearchAnalyticsSummaryOut(
            total_searches=total_searches,
            unique_queries=len(rows),
            total_clicks=total_clicks,
            click_through_rate=ctr,
            zero_result_queries=zero_res,
            popular_queries=popular,
            avg_latency_ms=avg_lat,
            trending_snapshots_count=snap_cnt,
        )
