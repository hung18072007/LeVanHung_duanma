"""Configurable MVP Social Feed Ranking Engine.

Lưu ý kiến trúc: Đây là thuật toán ranking MVP dựa trên các tín hiệu trọng số cấu hình tập trung
(recency, engagement, relationship, interest, diversity, quality). Tách riêng module để dễ dàng
nâng cấp hoặc thay thế bằng mô hình AI/ML ranking trong tương lai.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from modules.social_feed.models import Post


@dataclass(frozen=True, slots=True)
class RankingWeights:
    """Trọng số cấu hình tập trung cho Feed Ranking MVP."""

    recency_weight: float = 0.25
    engagement_weight: float = 0.30
    relationship_weight: float = 0.20
    interest_weight: float = 0.15
    quality_weight: float = 0.10
    unseen_boost: float = 1.25
    self_post_multiplier: float = 0.75
    sponsored_multiplier: float = 0.90
    consecutive_author_penalty: float = 0.45
    gravity: float = 1.25


DEFAULT_RANKING_WEIGHTS = RankingWeights()


def compute_base_engagement_score(
    post: Post,
    *,
    weights: RankingWeights = DEFAULT_RANKING_WEIGHTS,
) -> float:
    """Tính điểm tương tác chuẩn hóa theo tuổi bài viết để index & phân trang ổn định."""
    now = datetime.now(UTC)
    pub = post.published_at if post.published_at.tzinfo else post.published_at.replace(tzinfo=UTC)
    age_hours = max(0.0, (now - pub).total_seconds() / 3600.0)
    raw = (
        (post.views_count or 0) * 0.2
        + (post.likes_count or 0) * 2.0
        + (post.comments_count or 0) * 3.5
        + (post.shares_count or 0) * 4.0
        + (post.bookmarks_count or 0) * 3.0
        + 10.0
    )
    return float(raw / ((age_hours + 2.0) ** weights.gravity))


@dataclass(frozen=True, slots=True)
class ViewerSignals:
    viewer_id: uuid.UUID | None
    following_ids: set[uuid.UUID]
    preferred_post_types: dict[str, int]
    interested_tags: set[str]
    seen_post_ids: set[uuid.UUID]


def compute_personalized_score(
    post: Post,
    *,
    post_tags: set[str],
    signals: ViewerSignals,
    weights: RankingWeights = DEFAULT_RANKING_WEIGHTS,
) -> float:
    """Kết hợp Recency, Engagement, Relationship, Interest, Diversity & Quality (MVP)."""
    now = datetime.now(UTC)
    pub = post.published_at if post.published_at.tzinfo else post.published_at.replace(tzinfo=UTC)
    age_hours = max(0.0, (now - pub).total_seconds() / 3600.0)

    recency_score = 100.0 / (1.0 + age_hours / 6.0)
    engagement_score = compute_base_engagement_score(post, weights=weights)
    relationship_score = 40.0 if post.author_id in signals.following_ids else 5.0

    tag_overlap = len(post_tags & signals.interested_tags)
    type_affinity = min(20.0, float(signals.preferred_post_types.get(post.post_type, 0)) * 2.0)
    interest_score = tag_overlap * 15.0 + type_affinity

    quality_score = 20.0 if (post.caption or "").strip() else 8.0
    if post.moderation_status != "APPROVED":
        quality_score = 0.0

    combined = (
        recency_score * weights.recency_weight
        + engagement_score * weights.engagement_weight
        + relationship_score * weights.relationship_weight
        + interest_score * weights.interest_weight
        + quality_score * weights.quality_weight
    )

    if post.id not in signals.seen_post_ids:
        combined *= weights.unseen_boost
    if signals.viewer_id is not None and post.author_id == signals.viewer_id:
        combined *= weights.self_post_multiplier
    if post.is_sponsored:
        combined *= weights.sponsored_multiplier
    return float(round(combined, 6))


def apply_author_diversity(
    scored_posts: list[tuple[Post, float]],
    *,
    weights: RankingWeights = DEFAULT_RANKING_WEIGHTS,
) -> list[Post]:
    """Giảm hiện tượng hiển thị liên tiếp bài từ cùng một tác giả trên trang feed."""
    if len(scored_posts) <= 2:
        return [p for p, _ in scored_posts]

    pool = sorted(scored_posts, key=lambda pair: (pair[1], pair[0].id), reverse=True)
    ordered: list[Post] = []
    last_author: uuid.UUID | None = None
    author_counts: dict[uuid.UUID, int] = {}

    while pool:
        best_idx = 0
        best_effective = -1.0
        for idx, (post, score) in enumerate(pool):
            penalty = 1.0
            if last_author == post.author_id:
                penalty *= weights.consecutive_author_penalty
            seen_count = author_counts.get(post.author_id, 0)
            if seen_count > 0:
                penalty *= 1.0 / (1.0 + seen_count * 0.35)
            eff = score * penalty
            if eff > best_effective:
                best_effective = eff
                best_idx = idx

        chosen_post, _ = pool.pop(best_idx)
        ordered.append(chosen_post)
        last_author = chosen_post.author_id
        author_counts[chosen_post.author_id] = author_counts.get(chosen_post.author_id, 0) + 1

    return ordered
