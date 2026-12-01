import math
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from modules.recommendations.embedder import (
    cosine_similarity,
    embed_text,
    merge_weighted_vectors,
)
from modules.recommendations.models import PostEmbedding, UserInterestProfile
from modules.recommendations.schemas import (
    RebuildProfileOut,
    RecommendationFeedOut,
    RecommendedPostItemOut,
)
from modules.social_feed.facade import SocialFeedFacade
from modules.social_feed.models import Post
from modules.users_auth.facade import UsersFacade


class RecommendationService:
    """Two-Tower Semantic Vector Retrieval + Personalized Feed Reranking (Phase 6)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)
        self._feed = SocialFeedFacade(session)

    async def _ensure_post_embeddings(self, posts: list[Post]) -> dict[uuid.UUID, list[float]]:
        if not posts:
            return {}
        post_ids = [p.id for p in posts]
        existing = (
            (
                await self._session.execute(
                    select(PostEmbedding).where(PostEmbedding.post_id.in_(post_ids))
                )
            )
            .scalars()
            .all()
        )
        by_id: dict[uuid.UUID, list[float]] = {
            row.post_id: list(row.vector_json) for row in existing
        }
        created_any = False
        for p in posts:
            if p.id not in by_id:
                vec = embed_text(p.caption, post_type=p.post_type)
                self._session.add(
                    PostEmbedding(
                        post_id=p.id,
                        vector_json=vec,
                        token_count=len(p.caption.split()),
                    )
                )
                by_id[p.id] = vec
                created_any = True
        if created_any:
            await self._session.flush()
        return by_id

    async def rebuild_user_profile(self, user_id: uuid.UUID) -> RebuildProfileOut:
        signals = await self._feed.get_user_interaction_signals(user_id)
        posts = [p for p, _ in signals]
        emb_map = await self._ensure_post_embeddings(posts)

        weighted_vecs: list[tuple[list[float], float]] = []
        type_scores: dict[str, float] = {}
        total_weight = 0.0
        for p, w in signals:
            vec = emb_map.get(p.id)
            if vec:
                weighted_vecs.append((vec, w))
            type_scores[p.post_type] = type_scores.get(p.post_type, 0.0) + w
            total_weight += w

        user_vec = merge_weighted_vectors(weighted_vecs)
        preferred_types = (
            {k: round(v / total_weight, 4) for k, v in type_scores.items()}
            if total_weight > 0
            else {}
        )

        row = (
            await self._session.execute(
                select(UserInterestProfile).where(UserInterestProfile.user_id == user_id)
            )
        ).scalar_one_or_none()
        now = datetime.now(UTC)
        if row is None:
            row = UserInterestProfile(
                user_id=user_id,
                vector_json=user_vec,
                preferred_types_json=preferred_types,
                signal_count=len(signals),
                updated_at=now,
            )
            self._session.add(row)
        else:
            row.vector_json = user_vec
            row.preferred_types_json = preferred_types
            row.signal_count = len(signals)
            row.updated_at = now

        await self._session.commit()
        return RebuildProfileOut(
            user_id=user_id,
            signal_count=len(signals),
            preferred_types=preferred_types,
            updated_at=row.updated_at,
        )

    async def get_personalized_for_you(
        self,
        *,
        viewer_id: uuid.UUID | None,
        limit: int = 20,
        post_type: str | None = None,
    ) -> RecommendationFeedOut:
        blocked_ids = await self._users.get_blocked_user_ids(viewer_id)
        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )
        candidates = await self._feed.get_recommendation_candidates(
            viewer_id=viewer_id,
            blocked_ids=blocked_ids,
            following_ids=following_ids,
            post_type=post_type,
            limit=max(limit * 3, 60),
        )
        emb_map = await self._ensure_post_embeddings(candidates)

        personalized = False
        user_vec: list[float] = []
        signal_count = 0

        if viewer_id is not None and await self._users.get_personalized_feed_allowed(viewer_id):
            rebuilt = await self.rebuild_user_profile(viewer_id)
            signal_count = rebuilt.signal_count
            if signal_count > 0:
                profile = (
                    await self._session.execute(
                        select(UserInterestProfile).where(UserInterestProfile.user_id == viewer_id)
                    )
                ).scalar_one_or_none()
                if profile is not None:
                    user_vec = list(profile.vector_json)
                    personalized = True
        else:
            await self._session.commit()

        scored: list[tuple[Post, float, str]] = []
        for p in candidates:
            norm_eng = min(1.0, math.log1p(max(0.0, float(p.engagement_score))) / 8.0)
            affinity = 1.0 if p.author_id in following_ids else 0.0
            if personalized and user_vec:
                sim = max(0.0, cosine_similarity(user_vec, emb_map.get(p.id, [])))
                score = round(0.55 * sim + 0.35 * norm_eng + 0.10 * affinity, 4)
                if sim >= 0.25:
                    reason = "Khớp chủ đề bạn quan tâm"
                elif affinity > 0:
                    reason = "Từ nhà sáng tạo bạn theo dõi"
                else:
                    reason = "Phù hợp xu hướng gần đây"
            else:
                score = round(0.85 * norm_eng + 0.15 * affinity, 4)
                reason = "Xu hướng nổi bật trên VYRO"
            scored.append((p, score, reason))

        scored.sort(key=lambda item: (item[1], item[0].engagement_score), reverse=True)
        top_scored = scored[:limit]

        hydrated = await self._feed.hydrate_posts([p for p, _, _ in top_scored], viewer_id)
        hydrated_by_id = {post.id: post for post in hydrated}

        items: list[RecommendedPostItemOut] = []
        for p, score, reason in top_scored:
            post_out = hydrated_by_id.get(p.id)
            if post_out is not None:
                items.append(
                    RecommendedPostItemOut(
                        post=post_out,
                        relevance_score=score,
                        match_reason=reason,
                    )
                )

        return RecommendationFeedOut(
            personalized=personalized,
            signal_count=signal_count,
            items=items,
        )
