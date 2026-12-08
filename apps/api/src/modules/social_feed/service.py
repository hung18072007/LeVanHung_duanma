import base64
import json
import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.config import get_settings
from core_shared.database import generate_uuid7
from core_shared.event_bus import DomainEvent, event_bus
from core_shared.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from core_shared.redis_client import get_redis_client
from modules.media_pipeline.facade import MediaFacade
from modules.social_feed.models import (
    Comment,
    CommentLike,
    Hashtag,
    Post,
    PostBookmark,
    PostHashtag,
    PostLike,
    PostMedia,
    PostShare,
    WatchEvent,
)
from modules.social_feed.ranking import (
    ViewerSignals,
    apply_author_diversity,
    compute_base_engagement_score,
    compute_personalized_score,
)
from modules.social_feed.schemas import (
    CommentOut,
    CreateCommentRequest,
    CreatePostRequest,
    HashtagOut,
    InteractionCountOut,
    PostAuthorOut,
    PostMediaOut,
    PostOut,
    PostViewOut,
    PostViewRequest,
    SearchResultOut,
    ShareLinkOut,
    UpdateCommentRequest,
    UpdatePostRequest,
    WatchEventsBatchRequest,
    WatchHistoryItemOut,
)
from modules.system_configs.service import SystemConfigService
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User, UserPrivacySetting, UserProfile

HASHTAG_RE = re.compile(r"#([a-zA-Z0-9_\u00C0-\u024F\u1E00-\u1EFF]{1,50})")
MENTION_RE = re.compile(r"(?<![A-Za-z0-9_])@([a-zA-Z0-9_.]{3,30})")


def _encode_cursor(payload: dict[str, object]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_cursor(cursor: str | None) -> dict[str, object] | None:
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
        data = json.loads(raw)
        return dict(data) if isinstance(data, dict) else None
    except Exception as exc:
        raise ValidationAppError(
            code="INVALID_CURSOR", message="Cursor phân trang không hợp lệ."
        ) from exc


def _extract_hashtags(
    caption: str, extra_hashtags: list[str] | None = None
) -> list[tuple[str, str]]:
    seen: dict[str, str] = {}
    for match in HASHTAG_RE.finditer(caption):
        display = match.group(1)
        norm = display.lower()
        if norm not in seen:
            seen[norm] = display
    for raw in extra_hashtags or []:
        cleaned = raw.strip().lstrip("#")
        if not cleaned or len(cleaned) > 50:
            continue
        norm = cleaned.lower()
        if norm not in seen:
            seen[norm] = cleaned
    return list(seen.items())


def _compute_engagement_score(post: Post) -> float:
    return compute_base_engagement_score(post)


class SocialFeedService:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)
        self._media = MediaFacade(session)

    async def _hydrate_posts(self, posts: list[Post], viewer_id: uuid.UUID | None) -> list[PostOut]:
        if not posts:
            return []
        post_ids = [p.id for p in posts]
        author_ids = [p.author_id for p in posts]

        authors_map = await self._users.get_author_summaries(author_ids)
        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )

        pm_rows = (
            (
                await self._session.execute(
                    select(PostMedia)
                    .where(PostMedia.post_id.in_(post_ids))
                    .order_by(PostMedia.sort_order.asc())
                )
            )
            .scalars()
            .all()
        )
        media_map = await self._media.get_media_map([pm.media_id for pm in pm_rows])

        pm_by_post: dict[uuid.UUID, list[PostMediaOut]] = {}
        for pm in pm_rows:
            m = media_map.get(pm.media_id)
            if m is None:
                continue
            pm_by_post.setdefault(pm.post_id, []).append(
                PostMediaOut(
                    media_id=m.id,
                    media_kind=m.media_kind,
                    sort_order=pm.sort_order,
                    alt_text=pm.alt_text,
                    hls_manifest_url=m.hls_manifest_url,
                    mp4_fallback_url=m.mp4_fallback_url,
                    public_url=m.public_url,
                    thumbnail_url=m.thumbnail_url,
                    width=m.width,
                    height=m.height,
                    duration_ms=m.duration_ms,
                )
            )

        tag_rows = (
            await self._session.execute(
                select(PostHashtag.post_id, Hashtag.display_tag)
                .join(Hashtag, PostHashtag.hashtag_id == Hashtag.id)
                .where(PostHashtag.post_id.in_(post_ids))
            )
        ).all()
        tags_by_post: dict[uuid.UUID, list[str]] = {}
        for pid, tag in tag_rows:
            tags_by_post.setdefault(pid, []).append(tag)

        liked_ids: set[uuid.UUID] = set()
        bookmarked_ids: set[uuid.UUID] = set()
        if viewer_id is not None:
            liked_ids = set(
                (
                    await self._session.execute(
                        select(PostLike.post_id).where(
                            PostLike.user_id == viewer_id, PostLike.post_id.in_(post_ids)
                        )
                    )
                )
                .scalars()
                .all()
            )
            bookmarked_ids = set(
                (
                    await self._session.execute(
                        select(PostBookmark.post_id).where(
                            PostBookmark.user_id == viewer_id, PostBookmark.post_id.in_(post_ids)
                        )
                    )
                )
                .scalars()
                .all()
            )

        results: list[PostOut] = []
        for post in posts:
            author = authors_map.get(post.author_id)
            if author is None:
                continue
            results.append(
                PostOut(
                    id=post.id,
                    post_type=post.post_type,
                    caption=post.caption,
                    visibility=post.visibility,
                    status=post.status,
                    allow_comments=post.allow_comments,
                    is_sponsored=bool(post.is_sponsored),
                    views_count=post.views_count,
                    likes_count=post.likes_count,
                    comments_count=post.comments_count,
                    shares_count=post.shares_count,
                    bookmarks_count=post.bookmarks_count,
                    published_at=post.published_at,
                    updated_at=post.updated_at,
                    author=PostAuthorOut(
                        id=author.id,
                        username=author.username,
                        display_name=author.display_name,
                        avatar_url=author.avatar_url,
                        is_verified=author.is_verified,
                    ),
                    media=pm_by_post.get(post.id, []),
                    hashtags=tags_by_post.get(post.id, []),
                    is_liked=post.id in liked_ids,
                    is_bookmarked=post.id in bookmarked_ids,
                    is_following_author=post.author_id in following_ids,
                )
            )
        return results

    async def _validate_post_media(
        self,
        *,
        author_id: uuid.UUID,
        post_type: str,
        caption: str,
        media_items: list[object],
        max_images: int,
    ) -> None:
        from modules.social_feed.schemas import PostMediaInput

        items: list[PostMediaInput] = [m for m in media_items if isinstance(m, PostMediaInput)]
        if post_type == "VIDEO":
            if len(items) != 1:
                raise ValidationAppError(
                    code="VIDEO_MEDIA_REQUIRED",
                    message="Bài đăng Video phải đính kèm đúng 1 tệp video.",
                )
            await self._media.require_owned_ready_media(
                owner_id=author_id,
                media_id=items[0].media_id,
                allowed_kinds=("VIDEO",),
            )
        elif post_type == "IMAGE":
            if not (1 <= len(items) <= max_images):
                raise ValidationAppError(
                    code="MEDIA_LIMIT_EXCEEDED",
                    message=f"Bài đăng Ảnh phải có từ 1 đến {max_images} ảnh.",
                )
            for item in items:
                await self._media.require_owned_ready_media(
                    owner_id=author_id,
                    media_id=item.media_id,
                    allowed_kinds=("IMAGE",),
                )
        elif post_type == "MIXED":
            if not items and not caption:
                raise ValidationAppError(
                    code="EMPTY_POST",
                    message="Bài viết kết hợp cần có nội dung hoặc ít nhất 1 tệp media.",
                )
            if len(items) > max(max_images, 10):
                raise ValidationAppError(
                    code="MEDIA_LIMIT_EXCEEDED",
                    message="Số lượng media vượt quá giới hạn cho phép.",
                )
            for item in items:
                await self._media.require_owned_ready_media(
                    owner_id=author_id,
                    media_id=item.media_id,
                    allowed_kinds=("IMAGE", "VIDEO"),
                )
        else:
            if items:
                raise ValidationAppError(
                    code="TEXT_POST_NO_MEDIA",
                    message="Bài viết văn bản không đính kèm media.",
                )
            if not caption:
                raise ValidationAppError(
                    code="CAPTION_REQUIRED",
                    message="Nội dung bài viết văn bản không được để trống.",
                )

    async def _detach_post_hashtags(self, post_id: uuid.UUID, *, was_public: bool) -> None:
        links = (
            (await self._session.execute(select(PostHashtag).where(PostHashtag.post_id == post_id)))
            .scalars()
            .all()
        )
        if was_public and links:
            tag_ids = [lnk.hashtag_id for lnk in links]
            tags = (
                (await self._session.execute(select(Hashtag).where(Hashtag.id.in_(tag_ids))))
                .scalars()
                .all()
            )
            for t in tags:
                t.posts_count = max(0, int(t.posts_count) - 1)
                t.trend_score = max(0.0, float(t.trend_score) - 1.0)
        await self._session.execute(delete(PostHashtag).where(PostHashtag.post_id == post_id))

    async def _attach_post_hashtags(
        self,
        post_id: uuid.UUID,
        tags: list[tuple[str, str]],
        *,
        is_public_published: bool,
    ) -> None:
        for norm, display in tags:
            tag_row = (
                await self._session.execute(select(Hashtag).where(Hashtag.tag_normalized == norm))
            ).scalar_one_or_none()
            if tag_row is None:
                tag_row = Hashtag(
                    id=generate_uuid7(),
                    tag_normalized=norm,
                    display_tag=display,
                    posts_count=1 if is_public_published else 0,
                    trend_score=1.0 if is_public_published else 0.0,
                )
                self._session.add(tag_row)
                await self._session.flush()
            elif is_public_published:
                tag_row.posts_count += 1
                tag_row.trend_score += 1.0
            self._session.add(PostHashtag(post_id=post_id, hashtag_id=tag_row.id))

    async def _validate_mentions(self, author_id: uuid.UUID, text: str) -> None:
        usernames = {m.lower() for m in MENTION_RE.findall(text or "") if m}
        if not usernames:
            return
        rows = (
            (
                await self._session.execute(
                    select(User.id).where(
                        User.username.in_(list(usernames)),
                        User.deleted_at.is_(None),
                        User.status == "ACTIVE",
                    )
                )
            )
            .scalars()
            .all()
        )
        for target_id in rows:
            if not await self._users.can_mention_user(author_id, target_id):
                raise ForbiddenError(
                    code="MENTION_NOT_ALLOWED",
                    message="Quyền riêng tư của người dùng không cho phép bạn mention (@) họ.",
                )

    async def create_post(self, author_id: uuid.UUID, payload: CreatePostRequest) -> PostOut:
        limits = await SystemConfigService(self._session).get_public_media_limits()
        caption = payload.caption.strip()
        await self._validate_mentions(author_id, caption)

        effective_visibility = payload.visibility
        if "visibility" not in payload.model_fields_set:
            default_vis = (
                await self._session.execute(
                    select(UserPrivacySetting.default_post_visibility).where(
                        UserPrivacySetting.user_id == author_id
                    )
                )
            ).scalar_one_or_none()
            if default_vis == "FOLLOWERS":
                effective_visibility = "FOLLOWERS"
            elif default_vis == "PRIVATE":
                effective_visibility = "PRIVATE"
            elif default_vis == "PUBLIC":
                effective_visibility = "PUBLIC"

        await self._validate_post_media(
            author_id=author_id,
            post_type=payload.post_type,
            caption=caption,
            media_items=list(payload.media_items),
            max_images=limits.image_max_per_post,
        )

        now = datetime.now(UTC)
        is_published = payload.status == "PUBLISHED"
        post = Post(
            id=generate_uuid7(),
            author_id=author_id,
            post_type=payload.post_type,
            caption=caption,
            visibility=effective_visibility,
            status=payload.status,
            allow_comments=payload.allow_comments,
            is_sponsored=payload.is_sponsored,
            moderation_status="APPROVED",
            views_count=0,
            likes_count=0,
            comments_count=0,
            shares_count=0,
            bookmarks_count=0,
            published_at=now,
        )
        post.engagement_score = _compute_engagement_score(post)
        self._session.add(post)

        for idx, item in enumerate(payload.media_items):
            self._session.add(
                PostMedia(
                    post_id=post.id,
                    media_id=item.media_id,
                    sort_order=item.sort_order if item.sort_order is not None else idx,
                    alt_text=item.alt_text,
                )
            )

        tags = _extract_hashtags(caption, payload.hashtags)
        is_public_published = is_published and effective_visibility == "PUBLIC"
        await self._attach_post_hashtags(post.id, tags, is_public_published=is_public_published)

        if is_public_published:
            from modules.trust_safety.service import TrustSafetyService

            safety = await TrustSafetyService(self._session).screen_user_content(
                user_id=author_id,
                target_type="POST",
                target_id=post.id,
                text=caption,
            )
            if safety.decision == "REJECT":
                post.moderation_status = "PENDING_REVIEW"
                post.visibility = "PRIVATE"
            elif safety.decision == "ALLOW_WITH_LIMITATION":
                post.moderation_status = "LIMITED"

        if is_public_published and post.moderation_status == "APPROVED":
            await self._users.adjust_posts_count(author_id, 1)

        if is_published:
            from modules.analytics.ingestion import AnalyticsIngestionService

            await AnalyticsIngestionService(self._session).record_internal_event(
                event_type="CONTENT_PUBLISHED",
                user_id=author_id,
                creator_id=author_id,
                content_id=post.id,
                surface="CREATOR_HUB",
                dedup_key=f"pub:{post.id}",
                metadata={"content_type": post.post_type},
            )

        await self._session.commit()
        from modules.discovery_search.cache import search_cache

        await search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "trending:")
        if is_published:
            await event_bus.publish(
                DomainEvent(
                    event_name="post.published",
                    payload={"post_id": str(post.id), "author_id": str(author_id)},
                )
            )
        hydrated = await self._hydrate_posts([post], author_id)
        return hydrated[0]

    async def _require_visible_post(self, post_id: uuid.UUID, viewer_id: uuid.UUID | None) -> Post:
        post = (
            await self._session.execute(
                select(Post).where(Post.id == post_id, Post.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if post is None:
            raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài đăng.")
        if viewer_id != post.author_id and (
            post.moderation_status != "APPROVED" or post.status != "PUBLISHED"
        ):
            raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài đăng.")

        if viewer_id == post.author_id:
            return post

        if post.visibility == "PRIVATE":
            raise ForbiddenError(
                code="ACCESS_DENIED", message="Bài viết này đang ở chế độ riêng tư."
            )
        if await self._users.is_blocked_pair(viewer_id, post.author_id):
            raise ForbiddenError(code="ACCESS_DENIED", message="Bạn không thể xem nội dung này.")
        if not await self._users.can_view_author_posts(viewer_id, post.author_id):
            raise ForbiddenError(
                code="PRIVATE_ACCOUNT", message="Tài khoản này đang ở chế độ riêng tư."
            )
        if post.visibility == "FOLLOWERS" and (
            viewer_id is None or not await self._users.is_following(viewer_id, post.author_id)
        ):
            raise ForbiddenError(
                code="FOLLOWERS_ONLY",
                message="Chỉ người theo dõi mới xem được bài viết này.",
            )
        return post

    async def get_post(self, post_id: uuid.UUID, viewer_id: uuid.UUID | None) -> PostOut:
        post = await self._require_visible_post(post_id, viewer_id)
        hydrated = await self._hydrate_posts([post], viewer_id)
        if not hydrated:
            raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài đăng.")
        return hydrated[0]

    async def update_post(
        self, post_id: uuid.UUID, actor_id: uuid.UUID, payload: UpdatePostRequest
    ) -> PostOut:
        post = (
            await self._session.execute(
                select(Post).where(Post.id == post_id, Post.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if post is None:
            raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài đăng.")
        if post.author_id != actor_id:
            raise ForbiddenError(
                code="NOT_POST_OWNER", message="Bạn không thể chỉnh sửa bài của người khác."
            )

        was_public = post.status == "PUBLISHED" and post.visibility == "PUBLIC"
        new_caption = payload.caption.strip() if payload.caption is not None else post.caption
        if post.post_type == "TEXT" and not new_caption:
            raise ValidationAppError(
                code="CAPTION_REQUIRED",
                message="Nội dung bài viết văn bản không được để trống.",
            )

        if payload.media_items is not None:
            limits = await SystemConfigService(self._session).get_public_media_limits()
            await self._validate_post_media(
                author_id=actor_id,
                post_type=post.post_type,
                caption=new_caption,
                media_items=list(payload.media_items),
                max_images=limits.image_max_per_post,
            )
            await self._session.execute(delete(PostMedia).where(PostMedia.post_id == post.id))
            for idx, item in enumerate(payload.media_items):
                self._session.add(
                    PostMedia(
                        post_id=post.id,
                        media_id=item.media_id,
                        sort_order=item.sort_order if item.sort_order is not None else idx,
                        alt_text=item.alt_text,
                    )
                )

        if payload.caption is not None:
            post.caption = new_caption
        if payload.visibility is not None:
            post.visibility = payload.visibility
        if payload.allow_comments is not None:
            post.allow_comments = payload.allow_comments
        if payload.status is not None:
            if post.status == "DRAFT" and payload.status == "PUBLISHED":
                post.published_at = datetime.now(UTC)
            post.status = payload.status

        now_public = post.status == "PUBLISHED" and post.visibility == "PUBLIC"
        if payload.caption is not None or payload.hashtags is not None or was_public != now_public:
            await self._detach_post_hashtags(post.id, was_public=was_public)
            tags = _extract_hashtags(post.caption, payload.hashtags)
            await self._attach_post_hashtags(post.id, tags, is_public_published=now_public)

        if was_public != now_public:
            await self._users.adjust_posts_count(actor_id, 1 if now_public else -1)

        post.updated_at = datetime.now(UTC)
        post.engagement_score = _compute_engagement_score(post)
        await self._session.commit()
        from modules.discovery_search.cache import search_cache

        await search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "trending:")
        hydrated = await self._hydrate_posts([post], actor_id)
        return hydrated[0]

    async def delete_post(
        self, post_id: uuid.UUID, actor_id: uuid.UUID, *, is_moderator: bool = False
    ) -> None:
        post = (
            await self._session.execute(
                select(Post).where(Post.id == post_id, Post.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if post is None:
            raise NotFoundError(code="POST_NOT_FOUND", message="Không tìm thấy bài đăng.")
        if post.author_id != actor_id and not is_moderator:
            raise ForbiddenError(
                code="NOT_POST_OWNER", message="Bạn không thể xóa bài của người khác."
            )
        was_public = post.status == "PUBLISHED" and post.visibility == "PUBLIC"
        post.deleted_at = datetime.now(UTC)
        post.status = "DELETED"
        await self._detach_post_hashtags(post.id, was_public=was_public)
        if was_public:
            await self._users.adjust_posts_count(post.author_id, -1)
        from modules.analytics.ingestion import AnalyticsIngestionService

        await AnalyticsIngestionService(self._session).record_internal_event(
            event_type="CONTENT_DELETED",
            user_id=actor_id,
            creator_id=post.author_id,
            content_id=post.id,
            surface="CREATOR_HUB",
            dedup_key=f"del:{post.id}",
        )
        await self._session.commit()
        from modules.discovery_search.cache import search_cache

        await search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "trending:")

    async def list_my_drafts(self, author_id: uuid.UUID, limit: int = 20) -> list[PostOut]:
        rows = (
            (
                await self._session.execute(
                    select(Post)
                    .where(
                        Post.author_id == author_id,
                        Post.status == "DRAFT",
                        Post.deleted_at.is_(None),
                    )
                    .order_by(Post.updated_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return await self._hydrate_posts(list(rows), author_id)

    async def get_for_you_feed(
        self,
        *,
        viewer_id: uuid.UUID | None,
        cursor: str | None,
        limit: int,
        post_type: str | None,
    ) -> tuple[list[PostOut], str | None, bool]:
        blocked_ids = await self._users.get_blocked_user_ids(viewer_id)
        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )
        cur = _decode_cursor(cursor)

        # Lấy các tài khoản công khai + đang hoạt động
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
        if blocked_ids:
            stmt = stmt.where(~Post.author_id.in_(blocked_ids))
        muted_ids = await self._users.get_muted_post_author_ids(viewer_id)
        if muted_ids:
            stmt = stmt.where(~Post.author_id.in_(muted_ids))

        if viewer_id is not None:
            allowed_private = list(following_ids | {viewer_id})
            stmt = stmt.where(
                or_(
                    UserPrivacySetting.is_private_account.is_(False),
                    Post.author_id.in_(allowed_private),
                )
            )
        else:
            stmt = stmt.where(UserPrivacySetting.is_private_account.is_(False))

        if post_type in ("VIDEO", "IMAGE", "TEXT", "MIXED"):
            stmt = stmt.where(Post.post_type == post_type)

        if cur is not None:
            cur_score = float(cur["score"])  # type: ignore[arg-type]
            cur_id = uuid.UUID(str(cur["id"]))
            stmt = stmt.where(
                or_(
                    Post.engagement_score < cur_score,
                    and_(Post.engagement_score == cur_score, Post.id < cur_id),
                )
            )

        stmt = stmt.order_by(Post.engagement_score.desc(), Post.id.desc()).limit(limit + 1)
        rows = list((await self._session.execute(stmt)).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = (
            _encode_cursor({"score": page_rows[-1].engagement_score, "id": str(page_rows[-1].id)})
            if has_more and page_rows
            else None
        )

        # Áp dụng Configurable MVP Ranking + Author Diversity trên cửa sổ trang hiện tại
        # (giữ nguyên key cursor cuối trang để không trùng lặp khi phân trang)
        if len(page_rows) > 1:
            post_ids = [p.id for p in page_rows]
            tag_rows = (
                await self._session.execute(
                    select(PostHashtag.post_id, Hashtag.tag_normalized)
                    .join(Hashtag, PostHashtag.hashtag_id == Hashtag.id)
                    .where(PostHashtag.post_id.in_(post_ids))
                )
            ).all()
            tags_map: dict[uuid.UUID, set[str]] = {}
            for pid, norm in tag_rows:
                tags_map.setdefault(pid, set()).add(norm)

            seen_ids: set[uuid.UUID] = set()
            pref_types: dict[str, int] = {}
            interested_tags: set[str] = set()
            if viewer_id is not None:
                watched_rows = (
                    await self._session.execute(
                        select(WatchEvent.post_id, Post.post_type)
                        .join(Post, WatchEvent.post_id == Post.id)
                        .where(WatchEvent.user_id == viewer_id)
                        .order_by(WatchEvent.watched_at.desc())
                        .limit(50)
                    )
                ).all()
                for pid, ptype in watched_rows:
                    seen_ids.add(pid)
                    pref_types[ptype] = pref_types.get(ptype, 0) + 1
                liked_tag_rows = (
                    (
                        await self._session.execute(
                            select(Hashtag.tag_normalized)
                            .join(PostHashtag, Hashtag.id == PostHashtag.hashtag_id)
                            .join(PostLike, PostHashtag.post_id == PostLike.post_id)
                            .where(PostLike.user_id == viewer_id)
                            .limit(30)
                        )
                    )
                    .scalars()
                    .all()
                )
                interested_tags.update(liked_tag_rows)

            signals = ViewerSignals(
                viewer_id=viewer_id,
                following_ids=following_ids,
                preferred_post_types=pref_types,
                interested_tags=interested_tags,
                seen_post_ids=seen_ids,
            )
            scored = [
                (
                    p,
                    compute_personalized_score(
                        p, post_tags=tags_map.get(p.id, set()), signals=signals
                    ),
                )
                for p in page_rows
            ]
            page_rows = apply_author_diversity(scored)

        return await self._hydrate_posts(page_rows, viewer_id), next_cursor, has_more

    async def get_following_feed(
        self,
        *,
        viewer_id: uuid.UUID,
        cursor: str | None,
        limit: int,
    ) -> tuple[list[PostOut], str | None, bool]:
        following_ids = await self._users.get_following_ids(viewer_id)
        blocked_ids = await self._users.get_blocked_user_ids(viewer_id)
        muted_ids = await self._users.get_muted_post_author_ids(viewer_id)
        target_ids = (following_ids | {viewer_id}) - blocked_ids - muted_ids
        if not target_ids:
            return [], None, False

        cur = _decode_cursor(cursor)
        stmt = (
            select(Post)
            .join(User, Post.author_id == User.id)
            .where(
                Post.author_id.in_(target_ids),
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
                or_(
                    Post.visibility.in_(("PUBLIC", "FOLLOWERS")),
                    and_(Post.author_id == viewer_id, Post.visibility == "PRIVATE"),
                ),
                User.status == "ACTIVE",
                User.deleted_at.is_(None),
            )
        )
        if cur is not None:
            cur_dt = datetime.fromisoformat(str(cur["published_at"]))
            cur_id = uuid.UUID(str(cur["id"]))
            stmt = stmt.where(
                or_(
                    Post.published_at < cur_dt,
                    and_(Post.published_at == cur_dt, Post.id < cur_id),
                )
            )
        stmt = stmt.order_by(Post.published_at.desc(), Post.id.desc()).limit(limit + 1)
        rows = list((await self._session.execute(stmt)).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = (
            _encode_cursor(
                {
                    "published_at": page_rows[-1].published_at.isoformat(),
                    "id": str(page_rows[-1].id),
                }
            )
            if has_more and page_rows
            else None
        )
        return await self._hydrate_posts(page_rows, viewer_id), next_cursor, has_more

    async def get_user_posts(
        self,
        *,
        username: str,
        viewer_id: uuid.UUID | None,
        limit: int,
        cursor: str | None,
    ) -> tuple[list[PostOut], str | None, bool]:
        clean = username.strip().lower().lstrip("@")
        target = (
            await self._session.execute(
                select(User).where(User.username == clean, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if target is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")
        if not await self._users.can_view_author_posts(viewer_id, target.id):
            return [], None, False

        cur = _decode_cursor(cursor)
        allowed_vis = ["PUBLIC"]
        if viewer_id == target.id:
            allowed_vis = ["PUBLIC", "FOLLOWERS", "PRIVATE"]
        elif viewer_id is not None and await self._users.is_following(viewer_id, target.id):
            allowed_vis = ["PUBLIC", "FOLLOWERS"]

        stmt = select(Post).where(
            Post.author_id == target.id,
            Post.deleted_at.is_(None),
            Post.status == "PUBLISHED",
            Post.moderation_status == "APPROVED",
            Post.visibility.in_(allowed_vis),
        )
        if cur is not None:
            cur_dt = datetime.fromisoformat(str(cur["published_at"]))
            cur_id = uuid.UUID(str(cur["id"]))
            stmt = stmt.where(
                or_(Post.published_at < cur_dt, and_(Post.published_at == cur_dt, Post.id < cur_id))
            )
        stmt = stmt.order_by(Post.published_at.desc(), Post.id.desc()).limit(limit + 1)
        rows = list((await self._session.execute(stmt)).scalars().all())
        has_more = len(rows) > limit
        page_rows = rows[:limit]
        next_cursor = (
            _encode_cursor(
                {
                    "published_at": page_rows[-1].published_at.isoformat(),
                    "id": str(page_rows[-1].id),
                }
            )
            if has_more and page_rows
            else None
        )
        return await self._hydrate_posts(page_rows, viewer_id), next_cursor, has_more

    async def toggle_like_post(
        self, post_id: uuid.UUID, user_id: uuid.UUID, *, like: bool
    ) -> InteractionCountOut:
        post = await self._require_visible_post(post_id, user_id)
        existing = (
            await self._session.execute(
                select(PostLike).where(PostLike.post_id == post.id, PostLike.user_id == user_id)
            )
        ).scalar_one_or_none()

        if like and existing is None:
            self._session.add(PostLike(post_id=post.id, user_id=user_id))
            post.likes_count += 1
            post.engagement_score = _compute_engagement_score(post)
            await self._users.adjust_likes_received(post.author_id, 1)
            await self._session.commit()
            await event_bus.publish(
                DomainEvent(
                    event_name="post.liked",
                    payload={
                        "post_id": str(post.id),
                        "user_id": str(user_id),
                        "author_id": str(post.author_id),
                    },
                )
            )
        elif not like and existing is not None:
            await self._session.delete(existing)
            post.likes_count = max(0, post.likes_count - 1)
            post.engagement_score = _compute_engagement_score(post)
            await self._users.adjust_likes_received(post.author_id, -1)
            await self._session.commit()

        return InteractionCountOut(active=like, count=post.likes_count)

    async def list_post_likes(
        self,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        *,
        limit: int = 20,
        offset: int = 0,
    ) -> list[PostAuthorOut]:
        await self._require_visible_post(post_id, viewer_id)
        blocked = await self._users.get_blocked_user_ids(viewer_id)
        stmt = (
            select(PostLike.user_id)
            .where(PostLike.post_id == post_id)
            .order_by(PostLike.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        if blocked:
            stmt = stmt.where(~PostLike.user_id.in_(blocked))
        liker_ids = list((await self._session.execute(stmt)).scalars().all())
        authors = await self._users.get_author_summaries(liker_ids)
        out: list[PostAuthorOut] = []
        for uid in liker_ids:
            a = authors.get(uid)
            if a is None:
                continue
            out.append(
                PostAuthorOut(
                    id=a.id,
                    username=a.username,
                    display_name=a.display_name,
                    avatar_url=a.avatar_url,
                    is_verified=a.is_verified,
                )
            )
        return out

    async def toggle_bookmark_post(
        self, post_id: uuid.UUID, user_id: uuid.UUID, *, save: bool, collection_name: str = "Tất cả"
    ) -> InteractionCountOut:
        post = await self._require_visible_post(post_id, user_id)
        existing = (
            await self._session.execute(
                select(PostBookmark).where(
                    PostBookmark.post_id == post.id, PostBookmark.user_id == user_id
                )
            )
        ).scalar_one_or_none()

        if save and existing is None:
            self._session.add(
                PostBookmark(
                    post_id=post.id,
                    user_id=user_id,
                    collection_name=collection_name[:50] or "Tất cả",
                )
            )
            post.bookmarks_count += 1
            post.engagement_score = _compute_engagement_score(post)
            await self._session.commit()
        elif not save and existing is not None:
            await self._session.delete(existing)
            post.bookmarks_count = max(0, post.bookmarks_count - 1)
            post.engagement_score = _compute_engagement_score(post)
            await self._session.commit()

        return InteractionCountOut(active=save, count=post.bookmarks_count)

    async def list_bookmarked_posts(
        self, user_id: uuid.UUID, limit: int, offset: int = 0
    ) -> list[PostOut]:
        blocked = await self._users.get_blocked_user_ids(user_id)
        stmt = (
            select(Post)
            .join(PostBookmark, Post.id == PostBookmark.post_id)
            .where(
                PostBookmark.user_id == user_id,
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
            )
            .order_by(PostBookmark.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        if blocked:
            stmt = stmt.where(~Post.author_id.in_(blocked))
        posts = list((await self._session.execute(stmt)).scalars().all())
        return await self._hydrate_posts(posts, user_id)

    async def list_liked_posts(
        self, username: str, viewer_id: uuid.UUID | None, limit: int
    ) -> list[PostOut]:
        clean = username.strip().lower().lstrip("@")
        target = (
            await self._session.execute(
                select(User).where(User.username == clean, User.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if target is None:
            raise NotFoundError(code="USER_NOT_FOUND", message="Không tìm thấy người dùng.")
        _, show_liked = await self._users.get_privacy_flags(target.id)
        if not show_liked and viewer_id != target.id:
            return []
        if not await self._users.can_view_author_posts(viewer_id, target.id):
            return []

        stmt = (
            select(Post)
            .join(PostLike, Post.id == PostLike.post_id)
            .where(
                PostLike.user_id == target.id,
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
                Post.visibility == "PUBLIC",
            )
            .order_by(PostLike.created_at.desc())
            .limit(limit)
        )
        posts = list((await self._session.execute(stmt)).scalars().all())
        return await self._hydrate_posts(posts, viewer_id)

    async def record_share(
        self,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        *,
        share_type: str = "LINK",
        message: str | None = None,
    ) -> InteractionCountOut:
        post = await self._require_visible_post(post_id, viewer_id)

        # Chống spam tăng share ảo: với user đã đăng nhập, không tăng count lặp lại trong 10 phút
        should_increment = True
        if viewer_id is not None:
            recent_cutoff = datetime.now(UTC) - timedelta(minutes=10)
            existing = (
                await self._session.execute(
                    select(PostShare).where(
                        PostShare.post_id == post.id,
                        PostShare.user_id == viewer_id,
                        PostShare.share_type == share_type,
                        PostShare.created_at >= recent_cutoff,
                    )
                )
            ).scalar_one_or_none()
            if existing is not None:
                should_increment = False

        if should_increment:
            self._session.add(
                PostShare(
                    id=generate_uuid7(),
                    user_id=viewer_id,
                    post_id=post.id,
                    share_type=share_type,
                    message=message.strip()[:500] if message else None,
                )
            )
            post.shares_count += 1
            post.engagement_score = _compute_engagement_score(post)
            await self._session.commit()
            if viewer_id is not None and viewer_id != post.author_id:
                await event_bus.publish(
                    DomainEvent(
                        event_name="post.shared",
                        payload={
                            "post_id": str(post.id),
                            "user_id": str(viewer_id),
                            "author_id": str(post.author_id),
                        },
                    )
                )

        return InteractionCountOut(active=True, count=post.shares_count)

    async def get_share_link(self, post_id: uuid.UUID, viewer_id: uuid.UUID | None) -> ShareLinkOut:
        post = await self._require_visible_post(post_id, viewer_id)
        settings = get_settings()
        base = settings.web_base_url.rstrip("/")
        return ShareLinkOut(
            post_id=post.id,
            share_url=f"{base}/post/{post.id}",
            shares_count=post.shares_count,
        )

    async def record_post_view(
        self,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        payload: PostViewRequest,
    ) -> PostViewOut:
        post = await self._require_visible_post(post_id, viewer_id)
        actor_key = str(viewer_id) if viewer_id is not None else (payload.session_anon_id or "anon")
        dedupe_key = f"vyro:post_view:{post.id}:{actor_key}"

        already_viewed = False
        redis = get_redis_client()
        redis_checked = False
        if redis is not None:
            try:
                was_set = await redis.set(dedupe_key, "1", ex=300, nx=True)
                if was_set is None or was_set is False:
                    already_viewed = True
                    redis_checked = True
                elif was_set is True:
                    redis_checked = True
            except Exception:
                redis_checked = False

        if not redis_checked:
            cutoff = datetime.now(UTC) - timedelta(minutes=5)
            cond = (
                WatchEvent.user_id == viewer_id
                if viewer_id is not None
                else WatchEvent.session_anon_id == actor_key
            )
            recent_ev = (
                await self._session.execute(
                    select(WatchEvent.id).where(
                        WatchEvent.post_id == post.id,
                        cond,
                        WatchEvent.watched_at >= cutoff,
                    )
                )
            ).scalar_one_or_none()
            if recent_ev is not None:
                already_viewed = True

        if already_viewed:
            return PostViewOut(counted=False, views_count=post.views_count)

        self._session.add(
            WatchEvent(
                id=generate_uuid7(),
                user_id=viewer_id,
                session_anon_id=actor_key if viewer_id is None else None,
                post_id=post.id,
                watch_duration_ms=payload.watch_duration_ms,
                source_feed=payload.source_feed,
            )
        )
        post.views_count += 1
        post.engagement_score = _compute_engagement_score(post)
        await self._session.commit()
        return PostViewOut(counted=True, views_count=post.views_count)

    async def list_comments(
        self,
        *,
        post_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        parent_id: uuid.UUID | None,
        limit: int,
        offset: int = 0,
    ) -> list[CommentOut]:
        post = await self._require_visible_post(post_id, viewer_id)
        blocked = await self._users.get_blocked_user_ids(viewer_id)

        stmt = select(Comment).where(
            Comment.post_id == post_id,
            Comment.deleted_at.is_(None),
        )
        if viewer_id is None:
            stmt = stmt.where(Comment.moderation_status == "APPROVED")
        elif viewer_id != post.author_id:
            stmt = stmt.where(
                or_(
                    Comment.moderation_status == "APPROVED",
                    and_(
                        Comment.moderation_status == "PENDING_APPROVAL",
                        Comment.author_id == viewer_id,
                    ),
                )
            )
        else:
            stmt = stmt.where(Comment.moderation_status.in_(("APPROVED", "PENDING_APPROVAL")))
        if parent_id is None:
            stmt = stmt.where(Comment.parent_comment_id.is_(None)).order_by(
                Comment.is_pinned.desc(), Comment.likes_count.desc(), Comment.created_at.desc()
            )
        else:
            stmt = stmt.where(Comment.parent_comment_id == parent_id).order_by(
                Comment.created_at.asc()
            )

        if blocked:
            stmt = stmt.where(~Comment.author_id.in_(blocked))

        rows = list((await self._session.execute(stmt.offset(offset).limit(limit))).scalars().all())
        authors = await self._users.get_author_summaries([c.author_id for c in rows])
        liked_ids: set[uuid.UUID] = set()
        if viewer_id is not None and rows:
            liked_ids = set(
                (
                    await self._session.execute(
                        select(CommentLike.comment_id).where(
                            CommentLike.user_id == viewer_id,
                            CommentLike.comment_id.in_([c.id for c in rows]),
                        )
                    )
                )
                .scalars()
                .all()
            )

        result: list[CommentOut] = []
        for c in rows:
            author = authors.get(c.author_id)
            if author is None:
                continue
            result.append(
                CommentOut(
                    id=c.id,
                    post_id=c.post_id,
                    parent_comment_id=c.parent_comment_id,
                    reply_to_user_id=c.reply_to_user_id,
                    content=c.content,
                    likes_count=c.likes_count,
                    replies_count=c.replies_count,
                    is_pinned=c.is_pinned,
                    is_liked=c.id in liked_ids,
                    created_at=c.created_at,
                    updated_at=c.updated_at,
                    author=PostAuthorOut(
                        id=author.id,
                        username=author.username,
                        display_name=author.display_name,
                        avatar_url=author.avatar_url,
                        is_verified=author.is_verified,
                    ),
                )
            )
        return result

    async def list_comment_replies(
        self,
        *,
        comment_id: uuid.UUID,
        viewer_id: uuid.UUID | None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[CommentOut]:
        parent = (
            await self._session.execute(
                select(Comment).where(Comment.id == comment_id, Comment.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if parent is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Không tìm thấy bình luận.")
        return await self.list_comments(
            post_id=parent.post_id,
            viewer_id=viewer_id,
            parent_id=parent.id,
            limit=limit,
            offset=offset,
        )

    async def create_comment(
        self,
        *,
        post_id: uuid.UUID,
        author_id: uuid.UUID,
        payload: CreateCommentRequest,
    ) -> CommentOut:
        from modules.trust_safety.policies import has_active_enforcement

        comment_restriction = await has_active_enforcement(
            self._session, author_id, "COMMENT_RESTRICTION"
        )
        if comment_restriction is not None:
            raise ForbiddenError(
                code="COMMENT_RESTRICTED",
                message="Tài khoản của bạn đang bị hạn chế bình luận.",
            )

        post = await self._require_visible_post(post_id, author_id)
        if not post.allow_comments:
            raise ForbiddenError(
                code="COMMENTS_DISABLED",
                message="Tác giả đã tắt bình luận cho bài viết này.",
            )
        if not await self._users.can_comment_on_author(author_id, post.author_id):
            raise ForbiddenError(
                code="COMMENTS_RESTRICTED",
                message="Quyền riêng tư của tác giả không cho phép bạn bình luận.",
            )

        is_restricted_by_owner = await self._users.is_restricted_for(
            post.author_id, author_id, "comments"
        )
        await self._validate_mentions(author_id, payload.content.strip())

        root_parent_id: uuid.UUID | None = None
        reply_to_user_id: uuid.UUID | None = None
        if payload.parent_comment_id is not None:
            parent = (
                await self._session.execute(
                    select(Comment).where(
                        Comment.id == payload.parent_comment_id,
                        Comment.post_id == post.id,
                        Comment.deleted_at.is_(None),
                    )
                )
            ).scalar_one_or_none()
            if parent is None:
                raise NotFoundError(
                    code="COMMENT_NOT_FOUND", message="Bình luận gốc không tồn tại."
                )
            # Giữ cây bình luận tối đa 2 cấp
            root_parent_id = parent.parent_comment_id or parent.id
            reply_to_user_id = parent.author_id
            if root_parent_id == parent.id:
                parent.replies_count += 1
            else:
                root_parent = (
                    await self._session.execute(select(Comment).where(Comment.id == root_parent_id))
                ).scalar_one()
                root_parent.replies_count += 1

        comment = Comment(
            id=generate_uuid7(),
            post_id=post.id,
            author_id=author_id,
            parent_comment_id=root_parent_id,
            reply_to_user_id=reply_to_user_id,
            content=payload.content.strip(),
            moderation_status="PENDING_APPROVAL" if is_restricted_by_owner else "APPROVED",
        )
        self._session.add(comment)
        from modules.trust_safety.service import TrustSafetyService

        safety = await TrustSafetyService(self._session).screen_user_content(
            user_id=author_id,
            target_type="COMMENT",
            target_id=comment.id,
            text=comment.content,
        )
        if safety.decision == "REJECT":
            comment.moderation_status = "PENDING_APPROVAL"
        post.comments_count += 1
        post.engagement_score = _compute_engagement_score(post)
        await self._session.commit()

        await event_bus.publish(
            DomainEvent(
                event_name="post.commented",
                payload={
                    "post_id": str(post.id),
                    "comment_id": str(comment.id),
                    "actor_id": str(author_id),
                    "recipient_id": str(reply_to_user_id or post.author_id),
                    "is_reply": bool(root_parent_id),
                    "content": comment.content,
                },
            )
        )

        authors = await self._users.get_author_summaries([author_id])
        author = authors[author_id]
        return CommentOut(
            id=comment.id,
            post_id=comment.post_id,
            parent_comment_id=comment.parent_comment_id,
            reply_to_user_id=comment.reply_to_user_id,
            content=comment.content,
            likes_count=0,
            replies_count=0,
            is_pinned=False,
            is_liked=False,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
            author=PostAuthorOut(
                id=author.id,
                username=author.username,
                display_name=author.display_name,
                avatar_url=author.avatar_url,
                is_verified=author.is_verified,
            ),
        )

    async def update_comment(
        self, comment_id: uuid.UUID, actor_id: uuid.UUID, payload: UpdateCommentRequest
    ) -> CommentOut:
        comment = (
            await self._session.execute(
                select(Comment).where(Comment.id == comment_id, Comment.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if comment is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Không tìm thấy bình luận.")
        if comment.author_id != actor_id:
            raise ForbiddenError(
                code="FORBIDDEN", message="Bạn không có quyền chỉnh sửa bình luận này."
            )
        post = (
            await self._session.execute(
                select(Post).where(Post.id == comment.post_id, Post.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if post is None:
            raise NotFoundError(code="POST_NOT_FOUND", message="Bài viết đã bị xóa.")
        if not post.allow_comments:
            raise ForbiddenError(
                code="COMMENTS_DISABLED",
                message="Bài viết đã tắt bình luận.",
            )

        cleaned = payload.content.strip()
        if not cleaned:
            raise ValidationAppError(
                code="COMMENT_EMPTY", message="Nội dung bình luận không được để trống."
            )
        comment.content = cleaned
        comment.updated_at = datetime.now(UTC)
        await self._session.commit()

        authors = await self._users.get_author_summaries([actor_id])
        author = authors[actor_id]
        liked = (
            await self._session.execute(
                select(CommentLike.comment_id).where(
                    CommentLike.comment_id == comment.id, CommentLike.user_id == actor_id
                )
            )
        ).scalar_one_or_none()
        return CommentOut(
            id=comment.id,
            post_id=comment.post_id,
            parent_comment_id=comment.parent_comment_id,
            reply_to_user_id=comment.reply_to_user_id,
            content=comment.content,
            likes_count=comment.likes_count,
            replies_count=comment.replies_count,
            is_pinned=comment.is_pinned,
            is_liked=liked is not None,
            created_at=comment.created_at,
            updated_at=comment.updated_at,
            author=PostAuthorOut(
                id=author.id,
                username=author.username,
                display_name=author.display_name,
                avatar_url=author.avatar_url,
                is_verified=author.is_verified,
            ),
        )

    async def delete_comment(self, comment_id: uuid.UUID, actor_id: uuid.UUID) -> None:
        comment = (
            await self._session.execute(
                select(Comment).where(Comment.id == comment_id, Comment.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if comment is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Không tìm thấy bình luận.")
        post = (
            await self._session.execute(select(Post).where(Post.id == comment.post_id))
        ).scalar_one()
        if comment.author_id != actor_id and post.author_id != actor_id:
            raise ForbiddenError(code="FORBIDDEN", message="Bạn không có quyền xóa bình luận này.")

        comment.deleted_at = datetime.now(UTC)
        post.comments_count = max(0, post.comments_count - 1)
        if comment.parent_comment_id is not None:
            parent = (
                await self._session.execute(
                    select(Comment).where(Comment.id == comment.parent_comment_id)
                )
            ).scalar_one_or_none()
            if parent is not None:
                parent.replies_count = max(0, parent.replies_count - 1)
        await self._session.commit()

    async def toggle_like_comment(
        self, comment_id: uuid.UUID, user_id: uuid.UUID, *, like: bool
    ) -> InteractionCountOut:
        comment = (
            await self._session.execute(
                select(Comment).where(Comment.id == comment_id, Comment.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if comment is None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Không tìm thấy bình luận.")
        existing = (
            await self._session.execute(
                select(CommentLike).where(
                    CommentLike.comment_id == comment.id, CommentLike.user_id == user_id
                )
            )
        ).scalar_one_or_none()
        if like and existing is None:
            self._session.add(CommentLike(comment_id=comment.id, user_id=user_id))
            comment.likes_count += 1
            await self._session.commit()
        elif not like and existing is not None:
            await self._session.delete(existing)
            comment.likes_count = max(0, comment.likes_count - 1)
            await self._session.commit()
        return InteractionCountOut(active=like, count=comment.likes_count)

    async def pin_comment(self, comment_id: uuid.UUID, actor_id: uuid.UUID) -> CommentOut:
        comment = (
            await self._session.execute(
                select(Comment).where(Comment.id == comment_id, Comment.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if comment is None or comment.parent_comment_id is not None:
            raise NotFoundError(code="COMMENT_NOT_FOUND", message="Chỉ ghim được bình luận gốc.")
        post = (
            await self._session.execute(select(Post).where(Post.id == comment.post_id))
        ).scalar_one()
        if post.author_id != actor_id:
            raise ForbiddenError(code="FORBIDDEN", message="Chỉ tác giả bài viết mới được ghim.")
        comment.is_pinned = not comment.is_pinned
        await self._session.commit()
        items = await self.list_comments(
            post_id=post.id, viewer_id=actor_id, parent_id=None, limit=50
        )
        for item in items:
            if item.id == comment.id:
                return item
        raise NotFoundError(code="COMMENT_NOT_FOUND", message="Không tìm thấy bình luận.")

    async def search(
        self, *, q: str, search_type: str, viewer_id: uuid.UUID | None, limit: int
    ) -> SearchResultOut:
        term = q.strip()[:100]
        if not term:
            raise ValidationAppError(code="QUERY_TOO_SHORT", message="Từ khóa tìm kiếm quá ngắn.")
        pattern = f"%{term}%"
        blocked = await self._users.get_blocked_user_ids(viewer_id)

        users_out: list[PostAuthorOut] = []
        posts_out: list[PostOut] = []
        hashtags_out: list[HashtagOut] = []

        if search_type in ("all", "users"):
            u_stmt = (
                select(User, UserProfile)
                .join(UserProfile, User.id == UserProfile.user_id)
                .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
                .where(
                    User.deleted_at.is_(None),
                    User.status == "ACTIVE",
                    or_(User.username.ilike(pattern), UserProfile.display_name.ilike(pattern)),
                    or_(UserPrivacySetting.allow_profile_discovery.is_(True), User.id == viewer_id)
                    if viewer_id is not None
                    else UserPrivacySetting.allow_profile_discovery.is_(True),
                )
                .limit(limit)
            )
            if blocked:
                u_stmt = u_stmt.where(~User.id.in_(blocked))
            for u, p in (await self._session.execute(u_stmt)).all():
                users_out.append(
                    PostAuthorOut(
                        id=u.id,
                        username=u.username,
                        display_name=p.display_name,
                        avatar_url=p.avatar_url,
                        is_verified=p.is_verified,
                    )
                )

        if search_type in ("all", "posts"):
            p_stmt = (
                select(Post)
                .join(User, Post.author_id == User.id)
                .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
                .where(
                    Post.deleted_at.is_(None),
                    Post.status == "PUBLISHED",
                    Post.moderation_status == "APPROVED",
                    Post.visibility == "PUBLIC",
                    User.status == "ACTIVE",
                    UserPrivacySetting.is_private_account.is_(False),
                    Post.caption.ilike(pattern),
                )
                .order_by(Post.engagement_score.desc())
                .limit(limit)
            )
            if blocked:
                p_stmt = p_stmt.where(~Post.author_id.in_(blocked))
            post_rows = list((await self._session.execute(p_stmt)).scalars().all())
            posts_out = await self._hydrate_posts(post_rows, viewer_id)

        if search_type in ("all", "hashtags"):
            tag_pattern = f"%{term.lstrip('#').lower()}%"
            t_rows = (
                (
                    await self._session.execute(
                        select(Hashtag)
                        .where(Hashtag.tag_normalized.ilike(tag_pattern))
                        .order_by(Hashtag.trend_score.desc())
                        .limit(limit)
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
                for t in t_rows
            ]

        return SearchResultOut(users=users_out, posts=posts_out, hashtags=hashtags_out)

    async def get_hashtag_posts(
        self,
        *,
        tag: str,
        sort: str,
        viewer_id: uuid.UUID | None,
        limit: int,
        offset: int = 0,
    ) -> list[PostOut]:
        norm = tag.strip().lstrip("#").lower()
        blocked = await self._users.get_blocked_user_ids(viewer_id)
        stmt = (
            select(Post)
            .join(PostHashtag, Post.id == PostHashtag.post_id)
            .join(Hashtag, PostHashtag.hashtag_id == Hashtag.id)
            .join(User, Post.author_id == User.id)
            .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
            .where(
                Hashtag.tag_normalized == norm,
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
                Post.visibility == "PUBLIC",
                User.status == "ACTIVE",
                UserPrivacySetting.is_private_account.is_(False),
            )
        )
        if blocked:
            stmt = stmt.where(~Post.author_id.in_(blocked))
        stmt = (
            stmt.order_by(Post.published_at.desc())
            if sort == "recent"
            else stmt.order_by(Post.engagement_score.desc())
        )
        rows = list((await self._session.execute(stmt.offset(offset).limit(limit))).scalars().all())
        return await self._hydrate_posts(rows, viewer_id)

    async def search_hashtags(
        self, q: str, *, limit: int = 20, offset: int = 0
    ) -> list[HashtagOut]:
        norm = q.strip().lstrip("#").lower()
        if not norm:
            return await self.get_trending_hashtags(limit=limit)
        rows = (
            (
                await self._session.execute(
                    select(Hashtag)
                    .where(
                        Hashtag.tag_normalized.ilike(f"%{norm}%"),
                        Hashtag.posts_count > 0,
                    )
                    .order_by(Hashtag.posts_count.desc(), Hashtag.trend_score.desc())
                    .offset(offset)
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            HashtagOut(
                tag=t.tag_normalized,
                display_tag=t.display_tag,
                posts_count=t.posts_count,
                trend_score=t.trend_score,
            )
            for t in rows
        ]

    async def get_trending_hashtags(self, limit: int = 15) -> list[HashtagOut]:
        rows = (
            (
                await self._session.execute(
                    select(Hashtag)
                    .where(Hashtag.posts_count > 0)
                    .order_by(Hashtag.trend_score.desc(), Hashtag.posts_count.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            HashtagOut(
                tag=t.tag_normalized,
                display_tag=t.display_tag,
                posts_count=t.posts_count,
                trend_score=t.trend_score,
            )
            for t in rows
        ]

    async def record_watch_events(
        self, viewer_id: uuid.UUID | None, payload: WatchEventsBatchRequest
    ) -> int:
        accepted = 0
        for item in payload.events:
            post = (
                await self._session.execute(
                    select(Post).where(Post.id == item.post_id, Post.deleted_at.is_(None))
                )
            ).scalar_one_or_none()
            if post is None:
                continue
            rate = 0.0
            if item.video_duration_ms and item.video_duration_ms > 0:
                rate = round(min(2.0, item.watch_duration_ms / item.video_duration_ms), 3)
            self._session.add(
                WatchEvent(
                    id=generate_uuid7(),
                    user_id=viewer_id,
                    session_anon_id=payload.session_anon_id if viewer_id is None else None,
                    post_id=post.id,
                    watch_duration_ms=item.watch_duration_ms,
                    video_duration_ms=item.video_duration_ms,
                    completion_rate=rate,
                    source_feed=item.source_feed,
                )
            )
            post.views_count += 1
            post.engagement_score = _compute_engagement_score(post)
            accepted += 1
        await self._session.commit()
        return accepted

    async def get_watch_history(
        self, user_id: uuid.UUID, limit: int = 30
    ) -> list[WatchHistoryItemOut]:
        rows = (
            await self._session.execute(
                select(WatchEvent, Post)
                .join(Post, WatchEvent.post_id == Post.id)
                .where(
                    WatchEvent.user_id == user_id,
                    Post.deleted_at.is_(None),
                    Post.status == "PUBLISHED",
                    Post.moderation_status == "APPROVED",
                )
                .order_by(WatchEvent.watched_at.desc())
                .limit(limit)
            )
        ).all()
        hydrated = await self._hydrate_posts([p for _, p in rows], user_id)
        post_map = {p.id: p for p in hydrated}
        out: list[WatchHistoryItemOut] = []
        for ev, p in rows:
            hp = post_map.get(p.id)
            if hp is None:
                continue
            out.append(
                WatchHistoryItemOut(
                    id=ev.id,
                    watched_at=ev.watched_at,
                    watch_duration_ms=ev.watch_duration_ms,
                    completion_rate=ev.completion_rate,
                    post=hp,
                )
            )
        return out

    async def clear_watch_history(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(WatchEvent).where(WatchEvent.user_id == user_id))
        await self._session.commit()
