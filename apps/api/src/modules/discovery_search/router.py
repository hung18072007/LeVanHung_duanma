import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.rate_limit import rate_limiter
from core_shared.schemas import ApiResponse
from modules.discovery_search.explore_recs import ExploreRecommendationService
from modules.discovery_search.schemas import (
    ExploreFeedOut,
    GlobalSearchResponseOut,
    HashtagDetailOut,
    RecommendationFeedbackRequest,
    SearchAnalyticsSummaryOut,
    SearchClickTrackRequest,
    SearchCommentItemOut,
    SearchHistoryItemOut,
    SearchSuggestionsOut,
    SearchUserItemOut,
    TrendingBundleOut,
    TrendingCreatorOut,
    TrendingTopicOut,
    UpdateUserInterestsRequest,
    UserInterestsOut,
)
from modules.discovery_search.service import DiscoverySearchService
from modules.social_feed.schemas import HashtagOut, PostOut
from modules.users_auth.dependencies import (
    AuthenticatedUser,
    get_current_user,
    get_optional_user,
    require_roles,
)

discovery_users_router = APIRouter(prefix="/users", tags=["Search & Interests — User Controls"])
discovery_router = APIRouter(tags=["Global Search & Smart Discovery"])


# ============================================================
# 1. Global Search & Suggestions
# ============================================================


@discovery_router.get("/search", response_model=ApiResponse[GlobalSearchResponseOut])
async def global_search(
    q: str = Query(min_length=1, max_length=120),
    type: Literal[
        "all", "users", "creators", "posts", "videos", "images", "hashtags", "comments"
    ] = Query(default="all"),
    sort: Literal["relevant", "recent", "viewed", "liked"] = Query(default="relevant"),
    verified_only: bool = Query(default=False),
    category: str | None = Query(default=None, max_length=50),
    days: int | None = Query(default=None, ge=1, le=3650),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[GlobalSearchResponseOut]:
    actor_key = f"u:{viewer.id}" if viewer else "anon"
    await rate_limiter.check(f"rl:search:{actor_key}", limit=90, window_seconds=60)
    res = await DiscoverySearchService(session).global_search(
        q=q,
        search_type=type,
        sort=sort,
        viewer_id=viewer.id if viewer else None,
        verified_only=verified_only,
        category=category,
        days=days,
        cursor=cursor,
        limit=limit,
        record_history=True,
    )
    return ApiResponse.ok(res, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.get("/search/suggestions", response_model=ApiResponse[SearchSuggestionsOut])
async def search_suggestions(
    q: str = Query(default="", max_length=120),
    limit: int = Query(default=8, ge=1, le=15),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SearchSuggestionsOut]:
    actor_key = f"u:{viewer.id}" if viewer else "anon"
    await rate_limiter.check(f"rl:suggest:{actor_key}", limit=120, window_seconds=60)
    return ApiResponse.ok(
        await DiscoverySearchService(session).get_suggestions(
            q=q, viewer_id=viewer.id if viewer else None, limit=limit
        )
    )


@discovery_router.get("/search/users", response_model=ApiResponse[list[SearchUserItemOut]])
async def search_users_only(
    q: str = Query(min_length=1, max_length=120),
    verified_only: bool = Query(default=False),
    category: str | None = Query(default=None, max_length=50),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SearchUserItemOut]]:
    res = await DiscoverySearchService(session).global_search(
        q=q,
        search_type="users",
        viewer_id=viewer.id if viewer else None,
        verified_only=verified_only,
        category=category,
        cursor=cursor,
        limit=limit,
        record_history=False,
    )
    return ApiResponse.ok(res.users, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.get("/search/posts", response_model=ApiResponse[list[PostOut]])
async def search_posts_only(
    q: str = Query(min_length=1, max_length=120),
    sort: Literal["relevant", "recent", "viewed", "liked"] = Query(default="relevant"),
    days: int | None = Query(default=None, ge=1, le=3650),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    res = await DiscoverySearchService(session).global_search(
        q=q,
        search_type="posts",
        sort=sort,
        viewer_id=viewer.id if viewer else None,
        days=days,
        cursor=cursor,
        limit=limit,
        record_history=False,
    )
    return ApiResponse.ok(res.posts, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.get("/search/videos", response_model=ApiResponse[list[PostOut]])
async def search_videos_only(
    q: str = Query(min_length=1, max_length=120),
    sort: Literal["relevant", "recent", "viewed", "liked"] = Query(default="relevant"),
    days: int | None = Query(default=None, ge=1, le=3650),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    res = await DiscoverySearchService(session).global_search(
        q=q,
        search_type="videos",
        sort=sort,
        viewer_id=viewer.id if viewer else None,
        days=days,
        cursor=cursor,
        limit=limit,
        record_history=False,
    )
    return ApiResponse.ok(res.videos, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.get("/search/hashtags", response_model=ApiResponse[list[HashtagOut]])
async def search_hashtags_only(
    q: str = Query(min_length=1, max_length=120),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[HashtagOut]]:
    res = await DiscoverySearchService(session).global_search(
        q=q,
        search_type="hashtags",
        viewer_id=viewer.id if viewer else None,
        cursor=cursor,
        limit=limit,
        record_history=False,
    )
    return ApiResponse.ok(res.hashtags, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.get("/search/comments", response_model=ApiResponse[list[SearchCommentItemOut]])
async def search_comments_only(
    q: str = Query(min_length=1, max_length=120),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SearchCommentItemOut]]:
    res = await DiscoverySearchService(session).global_search(
        q=q,
        search_type="comments",
        viewer_id=viewer.id if viewer else None,
        cursor=cursor,
        limit=limit,
        record_history=False,
    )
    return ApiResponse.ok(res.comments, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.post("/search/clicks", response_model=ApiResponse[dict[str, bool]])
async def track_search_click(
    payload: SearchClickTrackRequest,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await DiscoverySearchService(session).record_click(
        user_id=viewer.id if viewer else None, payload=payload
    )
    return ApiResponse.ok({"recorded": True})


# ============================================================
# 2. Private Search History & User Interests
# ============================================================


@discovery_users_router.get(
    "/me/search-history", response_model=ApiResponse[list[SearchHistoryItemOut]]
)
async def get_my_search_history(
    limit: int = Query(default=20, ge=1, le=50),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SearchHistoryItemOut]]:
    return ApiResponse.ok(
        await DiscoverySearchService(session).list_search_history(current_user.id, limit=limit)
    )


@discovery_users_router.delete("/me/search-history", response_model=ApiResponse[dict[str, bool]])
async def clear_my_search_history(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await DiscoverySearchService(session).clear_search_history(current_user.id)
    return ApiResponse.ok({"cleared": True})


@discovery_users_router.delete(
    "/me/search-history/{history_id}", response_model=ApiResponse[dict[str, bool]]
)
async def delete_my_search_history_item(
    history_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await DiscoverySearchService(session).delete_search_history_item(current_user.id, history_id)
    return ApiResponse.ok({"deleted": True})


@discovery_users_router.get("/me/followed-hashtags", response_model=ApiResponse[list[HashtagOut]])
async def list_my_followed_hashtags(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[HashtagOut]]:
    return ApiResponse.ok(
        await DiscoverySearchService(session).list_followed_hashtags(current_user.id)
    )


@discovery_users_router.get("/me/interests", response_model=ApiResponse[UserInterestsOut])
async def get_my_interests(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserInterestsOut]:
    return ApiResponse.ok(
        await ExploreRecommendationService(session).get_interests_out(current_user.id)
    )


@discovery_users_router.patch("/me/interests", response_model=ApiResponse[UserInterestsOut])
async def update_my_interests(
    payload: UpdateUserInterestsRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserInterestsOut]:
    return ApiResponse.ok(
        await ExploreRecommendationService(session).update_interests(current_user.id, payload)
    )


# ============================================================
# 3. Hashtag Detail & Follow (mount AFTER feed_router so /trending & /search win)
# ============================================================


@discovery_router.get("/hashtags/{tag}", response_model=ApiResponse[HashtagDetailOut])
async def get_hashtag_detail(
    tag: str,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[HashtagDetailOut]:
    return ApiResponse.ok(
        await DiscoverySearchService(session).get_hashtag_detail(
            tag, viewer_id=viewer.id if viewer else None
        )
    )


@discovery_router.post("/hashtags/{tag}/follow", response_model=ApiResponse[dict[str, bool]])
async def follow_hashtag(
    tag: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    return ApiResponse.ok(
        await DiscoverySearchService(session).toggle_follow_hashtag(
            current_user.id, tag, follow=True
        )
    )


@discovery_router.delete("/hashtags/{tag}/follow", response_model=ApiResponse[dict[str, bool]])
async def unfollow_hashtag(
    tag: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    return ApiResponse.ok(
        await DiscoverySearchService(session).toggle_follow_hashtag(
            current_user.id, tag, follow=False
        )
    )


# ============================================================
# 4. Smart Discovery (/explore) & Recommendation Controls
# ============================================================


@discovery_router.get("/explore", response_model=ApiResponse[ExploreFeedOut])
async def get_explore_bundle(
    window: Literal["1h", "6h", "24h", "7d"] = Query(default="24h"),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=12, ge=1, le=30),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[ExploreFeedOut]:
    res = await ExploreRecommendationService(session).get_explore_bundle(
        viewer_id=viewer.id if viewer else None,
        window=window,
        cursor=cursor,
        limit=limit,
    )
    return ApiResponse.ok(res, next_cursor=res.next_cursor, has_more=res.has_more)


@discovery_router.get("/explore/trending", response_model=ApiResponse[TrendingBundleOut])
async def get_explore_trending(
    window: Literal["1h", "6h", "24h", "7d"] = Query(default="24h"),
    limit: int = Query(default=12, ge=1, le=30),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[TrendingBundleOut]:
    return ApiResponse.ok(
        await ExploreRecommendationService(session).get_trending(
            window=window, viewer_id=viewer.id if viewer else None, limit=limit
        )
    )


@discovery_router.get("/explore/recommended", response_model=ApiResponse[list[PostOut]])
async def get_explore_recommended(
    post_type: Literal["VIDEO", "IMAGE", "TEXT", "MIXED"] | None = Query(default=None),
    cursor: str | None = Query(default=None),
    limit: int = Query(default=16, ge=1, le=40),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    items, next_cursor, has_more = await ExploreRecommendationService(
        session
    ).get_recommended_posts(
        viewer_id=viewer.id if viewer else None,
        post_type=post_type,
        cursor=cursor,
        limit=limit,
    )
    return ApiResponse.ok(items, next_cursor=next_cursor, has_more=has_more)


@discovery_router.get("/explore/creators", response_model=ApiResponse[list[TrendingCreatorOut]])
async def get_explore_creators(
    limit: int = Query(default=12, ge=1, le=30),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[TrendingCreatorOut]]:
    return ApiResponse.ok(
        await ExploreRecommendationService(session).get_explore_creators(
            viewer_id=viewer.id if viewer else None, limit=limit
        )
    )


@discovery_router.get("/explore/topics", response_model=ApiResponse[list[TrendingTopicOut]])
async def get_explore_topics(
    window: Literal["1h", "6h", "24h", "7d"] = Query(default="24h"),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[TrendingTopicOut]]:
    bundle = await ExploreRecommendationService(session).get_trending(
        window=window, viewer_id=viewer.id if viewer else None, limit=15
    )
    return ApiResponse.ok(bundle.topics)


@discovery_router.post(
    "/recommendations/{post_id}/feedback", response_model=ApiResponse[UserInterestsOut]
)
async def submit_recommendation_feedback(
    post_id: uuid.UUID,
    payload: RecommendationFeedbackRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[UserInterestsOut]:
    return ApiResponse.ok(
        await ExploreRecommendationService(session).submit_feedback(
            current_user.id, post_id, payload
        )
    )


# ============================================================
# 5. Admin Search & Trending Analytics (Aggregated / Privacy-safe)
# ============================================================


@discovery_router.get(
    "/admin/search/analytics", response_model=ApiResponse[SearchAnalyticsSummaryOut]
)
async def admin_search_analytics(
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SearchAnalyticsSummaryOut]:
    return ApiResponse.ok(await ExploreRecommendationService(session).get_admin_search_analytics())


@discovery_router.get("/admin/trending/analytics", response_model=ApiResponse[TrendingBundleOut])
async def admin_trending_analytics(
    window: Literal["1h", "6h", "24h", "7d"] = Query(default="24h"),
    _: AuthenticatedUser = Depends(require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[TrendingBundleOut]:
    from modules.discovery_search.trending import TrendingEngine
    from modules.social_feed.service import SocialFeedService

    feed = SocialFeedService(session)
    return ApiResponse.ok(
        await TrendingEngine(session).compute_trending(
            window=window,
            viewer_id=None,
            limit=15,
            hydrate_posts_fn=feed._hydrate_posts,
            persist_snapshot=True,
        )
    )
