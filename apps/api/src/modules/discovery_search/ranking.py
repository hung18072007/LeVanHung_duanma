import math
from datetime import UTC, datetime

from modules.discovery_search.query_processor import (
    ProcessedQuery,
    edit_distance_le_one,
    fold_for_matching,
)
from modules.social_feed.models import Hashtag, Post
from modules.users_auth.models import User, UserProfile


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def score_user_match(
    query: ProcessedQuery,
    *,
    user: User,
    profile: UserProfile,
    is_following: bool,
    mutual_followers_count: int,
    include_private_fields: bool = True,
) -> float:
    """Xếp hạng tìm kiếm User tách biệt: Exact Username -> Prefix -> Name -> Bio -> Quality."""
    uname_low = user.username.lower()
    dname_fold = fold_for_matching(profile.display_name)
    fname_fold = fold_for_matching(user.full_name or "") if include_private_fields else ""
    bio_fold = fold_for_matching(profile.bio or "") if include_private_fields else ""
    cat_fold = fold_for_matching(profile.creator_category or "")
    q_clean = query.folded_no_hash
    q_exact = query.exact_lower.lstrip("@")

    score = 0.0
    if uname_low == q_exact:
        score += 120.0
    elif uname_low.startswith(q_clean) and q_clean:
        score += 75.0
    elif q_clean and q_clean in uname_low:
        score += 42.0

    if dname_fold == q_clean and q_clean:
        score += 65.0
    elif dname_fold.startswith(q_clean) and q_clean:
        score += 45.0
    elif q_clean and q_clean in dname_fold:
        score += 28.0

    if q_clean and fname_fold and q_clean in fname_fold:
        score += 24.0
    if q_clean and cat_fold and q_clean in cat_fold:
        score += 18.0
    if q_clean and bio_fold and q_clean in bio_fold:
        score += 14.0

    # Đa token & tolerance lỗi gõ nhẹ
    uname_tokens = uname_low.replace("_", " ").replace(".", " ").split()
    dname_tokens = dname_fold.split()
    all_target_tokens = uname_tokens + dname_tokens + bio_fold.split()
    for tok in query.tokens:
        if any(t.startswith(tok) for t in all_target_tokens):
            score += 8.0
        elif any(edit_distance_le_one(tok, t) for t in all_target_tokens):
            score += 4.0

    if score <= 0.0:
        return 0.0

    # Tín hiệu phụ (không để follower count lấn át độ liên quan từ khóa)
    if profile.is_verified:
        score += 6.0
    if is_following:
        score += 5.0
    score += min(4.0, mutual_followers_count * 1.2)
    score += min(8.0, math.log1p(max(0, profile.followers_count)) * 1.1)
    return round(score, 4)


def score_post_match(
    query: ProcessedQuery,
    *,
    post: Post,
    hashtag_norms: list[str],
    creator_username: str,
    creator_display_name: str,
    is_following_author: bool,
    preferred_topics: set[str],
    similarity_bonus: float = 0.0,
) -> float:
    """Xếp hạng Post/Video: Exact/Text Relevance -> Hashtag -> Recency -> Engagement -> Affinity."""
    cap_raw = post.caption.lower()
    cap_fold = fold_for_matching(post.caption)
    creator_fold = fold_for_matching(f"{creator_username} {creator_display_name}")
    q_clean = query.folded_no_hash

    text_rel = 0.0
    if query.exact_lower and query.exact_lower in cap_raw:
        text_rel += 34.0
    elif q_clean and q_clean in cap_fold:
        text_rel += 28.0

    matched_tokens = 0
    cap_words = cap_fold.split()
    for tok in query.tokens:
        if any(w == tok for w in cap_words):
            text_rel += 12.0
            matched_tokens += 1
        elif any(w.startswith(tok) for w in cap_words):
            text_rel += 8.0
            matched_tokens += 1
        elif tok in cap_fold:
            text_rel += 5.0
            matched_tokens += 1

    # Hashtag relevance
    tag_rel = 0.0
    for norm in hashtag_norms:
        norm_fold = fold_for_matching(norm)
        if norm_fold == q_clean and q_clean:
            tag_rel += 30.0
        elif q_clean and q_clean in norm_fold:
            tag_rel += 16.0
        elif any(tok == norm_fold or norm_fold.startswith(tok) for tok in query.tokens):
            tag_rel += 10.0

    # Creator name inside post search
    if q_clean and q_clean in creator_fold:
        text_rel += 14.0

    if text_rel <= 0.0 and tag_rel <= 0.0 and similarity_bonus <= 0.05:
        return 0.0

    age_hours = max(0.0, (datetime.now(UTC) - _as_utc(post.published_at)).total_seconds() / 3600.0)
    recency_bonus = 18.0 / (1.0 + age_hours / 36.0)

    # Quality & anti-vanity: log-bounded engagement + watch signal
    quality_eng = (
        min(12.0, math.log1p(max(0, post.likes_count)) * 1.4)
        + min(10.0, math.log1p(max(0, post.views_count)) * 0.9)
        + min(8.0, math.log1p(max(0, post.comments_count + post.bookmarks_count * 2)) * 1.2)
    )
    personal_bonus = 6.0 if is_following_author else 0.0
    if any(t in preferred_topics for t in hashtag_norms):
        personal_bonus += 5.0
    personal_bonus += min(10.0, max(0.0, similarity_bonus) * 10.0)

    return round(text_rel + tag_rel + recency_bonus + quality_eng + personal_bonus, 4)


def score_hashtag_match(query: ProcessedQuery, *, tag: Hashtag) -> float:
    norm_fold = fold_for_matching(tag.tag_normalized)
    disp_fold = fold_for_matching(tag.display_tag)
    q_clean = query.folded_no_hash
    q_compact = q_clean.replace(" ", "")
    if not q_clean:
        return 0.0
    score = 0.0
    if norm_fold == q_clean or disp_fold == q_clean:
        score += 100.0
    elif norm_fold.startswith(q_clean) or disp_fold.startswith(q_clean):
        score += 65.0
    elif q_clean in norm_fold or q_clean in disp_fold:
        score += 35.0
    elif q_compact and (norm_fold == q_compact or disp_fold == q_compact):
        score += 80.0
    elif q_compact and (norm_fold.startswith(q_compact) or disp_fold.startswith(q_compact)):
        score += 50.0
    elif len(q_compact) >= 3 and (q_compact in norm_fold or q_compact in disp_fold):
        score += 25.0
    else:
        return 0.0
    score += min(15.0, float(tag.trend_score) * 0.5)
    score += min(10.0, math.log1p(max(0, tag.posts_count)) * 1.5)
    return round(score, 4)
