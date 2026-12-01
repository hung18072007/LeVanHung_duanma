import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.schemas import ApiResponse
from modules.admin_panel.models import ContentReport
from modules.social_feed.schemas import (
    CommentOut,
    CreateCommentRequest,
    CreatePostRequest,
    HashtagOut,
    InteractionCountOut,
    PostOut,
    ReportContentRequest,
    SearchResultOut,
    WatchEventsBatchRequest,
    WatchHistoryItemOut,
)
from modules.social_feed.service import SocialFeedService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user, get_optional_user

router = APIRouter(tags=["Social Feed & Discovery"])


@router.get("/feed/for-you", response_model=ApiResponse[list[PostOut]])
async def get_for_you_feed(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    post_type: str | None = Query(default=None),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    items, next_cursor, has_more = await SocialFeedService(session).get_for_you_feed(
        viewer_id=viewer.id if viewer else None,
        cursor=cursor,
        limit=limit,
        post_type=post_type,
    )
    return ApiResponse.ok(items, next_cursor=next_cursor, has_more=has_more)


@router.get("/feed/following", response_model=ApiResponse[list[PostOut]])
async def get_following_feed(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=15, ge=1, le=50),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    items, next_cursor, has_more = await SocialFeedService(session).get_following_feed(
        viewer_id=current_user.id,
        cursor=cursor,
        limit=limit,
    )
    return ApiResponse.ok(items, next_cursor=next_cursor, has_more=has_more)


@router.post("/feed/watch-events", status_code=202, response_model=ApiResponse[dict[str, int]])
async def record_watch_events(
    payload: WatchEventsBatchRequest,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    accepted = await SocialFeedService(session).record_watch_events(
        viewer.id if viewer else None, payload
    )
    return ApiResponse.ok({"accepted": accepted})


@router.get("/users/me/watch-history", response_model=ApiResponse[list[WatchHistoryItemOut]])
async def get_my_watch_history(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[WatchHistoryItemOut]]:
    return ApiResponse.ok(
        await SocialFeedService(session).get_watch_history(current_user.id, limit)
    )


@router.delete("/users/me/watch-history", response_model=ApiResponse[dict[str, bool]])
async def clear_my_watch_history(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await SocialFeedService(session).clear_watch_history(current_user.id)
    return ApiResponse.ok({"cleared": True})


@router.get("/users/me/bookmarks", response_model=ApiResponse[list[PostOut]])
async def get_my_bookmarks(
    limit: int = Query(default=30, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    return ApiResponse.ok(
        await SocialFeedService(session).list_bookmarked_posts(current_user.id, limit)
    )


@router.get("/users/{username}/posts", response_model=ApiResponse[list[PostOut]])
async def get_user_posts(
    username: str,
    cursor: str | None = Query(default=None),
    limit: int = Query(default=18, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    items, next_cursor, has_more = await SocialFeedService(session).get_user_posts(
        username=username,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
        cursor=cursor,
    )
    return ApiResponse.ok(items, next_cursor=next_cursor, has_more=has_more)


@router.get("/users/{username}/liked-posts", response_model=ApiResponse[list[PostOut]])
async def get_user_liked_posts(
    username: str,
    limit: int = Query(default=18, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    items = await SocialFeedService(session).list_liked_posts(
        username=username,
        viewer_id=viewer.id if viewer else None,
        limit=limit,
    )
    return ApiResponse.ok(items)


@router.post("/posts", status_code=201, response_model=ApiResponse[PostOut])
async def create_post(
    payload: CreatePostRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PostOut]:
    return ApiResponse.ok(await SocialFeedService(session).create_post(current_user.id, payload))


@router.get("/posts/{post_id}", response_model=ApiResponse[PostOut])
async def get_post_detail(
    post_id: uuid.UUID,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PostOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).get_post(post_id, viewer.id if viewer else None)
    )


@router.delete("/posts/{post_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_post(
    post_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await SocialFeedService(session).delete_post(post_id, current_user.id)
    return ApiResponse.ok({"deleted": True})


@router.post("/posts/{post_id}/like", response_model=ApiResponse[InteractionCountOut])
async def like_post(
    post_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).toggle_like_post(post_id, current_user.id, like=True)
    )


@router.delete("/posts/{post_id}/like", response_model=ApiResponse[InteractionCountOut])
async def unlike_post(
    post_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).toggle_like_post(post_id, current_user.id, like=False)
    )


@router.post("/posts/{post_id}/bookmark", response_model=ApiResponse[InteractionCountOut])
async def bookmark_post(
    post_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).toggle_bookmark_post(post_id, current_user.id, save=True)
    )


@router.delete("/posts/{post_id}/bookmark", response_model=ApiResponse[InteractionCountOut])
async def unbookmark_post(
    post_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).toggle_bookmark_post(post_id, current_user.id, save=False)
    )


@router.post("/posts/{post_id}/share", response_model=ApiResponse[InteractionCountOut])
async def share_post(
    post_id: uuid.UUID,
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).record_share(post_id, viewer.id if viewer else None)
    )


@router.post("/posts/{post_id}/report", status_code=201, response_model=ApiResponse[dict[str, str]])
async def report_post(
    post_id: uuid.UUID,
    payload: ReportContentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, str]]:
    report = ContentReport(
        reporter_id=current_user.id,
        source="USER_REPORT",
        target_type="POST",
        target_id=post_id,
        reason_code=payload.reason_code,
        description=payload.description,
        status="OPEN",
    )
    session.add(report)
    await session.commit()
    return ApiResponse.ok({"report_id": str(report.id), "status": report.status})


@router.get("/posts/{post_id}/comments", response_model=ApiResponse[list[CommentOut]])
async def list_post_comments(
    post_id: uuid.UUID,
    parent_id: uuid.UUID | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CommentOut]]:
    return ApiResponse.ok(
        await SocialFeedService(session).list_comments(
            post_id=post_id,
            viewer_id=viewer.id if viewer else None,
            parent_id=parent_id,
            limit=limit,
        )
    )


@router.post("/posts/{post_id}/comments", status_code=201, response_model=ApiResponse[CommentOut])
async def create_post_comment(
    post_id: uuid.UUID,
    payload: CreateCommentRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CommentOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).create_comment(
            post_id=post_id, author_id=current_user.id, payload=payload
        )
    )


@router.delete("/comments/{comment_id}", response_model=ApiResponse[dict[str, bool]])
async def delete_comment(
    comment_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, bool]]:
    await SocialFeedService(session).delete_comment(comment_id, current_user.id)
    return ApiResponse.ok({"deleted": True})


@router.post("/comments/{comment_id}/like", response_model=ApiResponse[InteractionCountOut])
async def like_comment(
    comment_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).toggle_like_comment(comment_id, current_user.id, like=True)
    )


@router.delete("/comments/{comment_id}/like", response_model=ApiResponse[InteractionCountOut])
async def unlike_comment(
    comment_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[InteractionCountOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).toggle_like_comment(
            comment_id, current_user.id, like=False
        )
    )


@router.post("/comments/{comment_id}/pin", response_model=ApiResponse[CommentOut])
async def pin_comment(
    comment_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CommentOut]:
    return ApiResponse.ok(await SocialFeedService(session).pin_comment(comment_id, current_user.id))


@router.get("/search", response_model=ApiResponse[SearchResultOut])
async def search_all(
    q: str = Query(min_length=1, max_length=100),
    type: str = Query(default="all", pattern="^(all|users|posts|hashtags)$"),
    limit: int = Query(default=15, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SearchResultOut]:
    return ApiResponse.ok(
        await SocialFeedService(session).search(
            q=q,
            search_type=type,
            viewer_id=viewer.id if viewer else None,
            limit=limit,
        )
    )


@router.get("/hashtags/trending", response_model=ApiResponse[list[HashtagOut]])
async def trending_hashtags(
    limit: int = Query(default=15, ge=1, le=50),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[HashtagOut]]:
    return ApiResponse.ok(await SocialFeedService(session).get_trending_hashtags(limit))


@router.get("/hashtags/{tag}/posts", response_model=ApiResponse[list[PostOut]])
async def hashtag_posts(
    tag: str,
    sort: str = Query(default="top", pattern="^(top|recent)$"),
    limit: int = Query(default=20, ge=1, le=50),
    viewer: AuthenticatedUser | None = Depends(get_optional_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostOut]]:
    return ApiResponse.ok(
        await SocialFeedService(session).get_hashtag_posts(
            tag=tag,
            sort=sort,
            viewer_id=viewer.id if viewer else None,
            limit=limit,
        )
    )
