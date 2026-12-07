import base64
import json
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.exceptions import NotFoundError, ValidationAppError
from modules.discovery_search.cache import search_cache
from modules.discovery_search.models import (
    SearchClickEvent,
    SearchDocument,
    SearchHistory,
    SearchQueryStat,
    UserFollowedHashtag,
    UserInterestSetting,
)
from modules.discovery_search.query_processor import fold_for_matching, process_search_query
from modules.discovery_search.ranking import (
    score_hashtag_match,
    score_post_match,
    score_user_match,
)
from modules.discovery_search.schemas import (
    AutocompleteHashtagSuggestionOut,
    AutocompleteUserSuggestionOut,
    GlobalSearchResponseOut,
    HashtagDetailOut,
    SearchClickTrackRequest,
    SearchCommentItemOut,
    SearchHistoryItemOut,
    SearchSuggestionsOut,
    SearchUserItemOut,
)
from modules.recommendations.embedder import cosine_similarity, embed_text
from modules.recommendations.models import PostEmbedding
from modules.social_feed.models import Comment, Hashtag, Post, PostHashtag
from modules.social_feed.schemas import HashtagOut, PostOut
from modules.social_feed.service import SocialFeedService
from modules.users_auth.facade import UsersFacade
from modules.users_auth.models import User, UserFollow, UserPrivacySetting, UserProfile


def _encode_offset_cursor(offset: int) -> str:
    raw = json.dumps({"offset": offset}).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def _decode_offset_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        return max(0, int(data.get("offset", 0)))
    except Exception:
        return 0


class DiscoverySearchService:
    """Global Search, Vietnamese Query Matching, Autocomplete, History & Hashtag Discovery."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)
        self._feed = SocialFeedService(session)

    async def index_post(self, post: Post, *, hashtags: list[str] | None = None) -> None:
        """Cập nhật SearchDocument cho bài viết/video/ảnh và xóa cache tìm kiếm."""
        tag_text = " ".join(f"#{t}" for t in (hashtags or []))
        raw = f"{post.caption} {tag_text}".strip()
        folded = fold_for_matching(raw)
        entity_type = "VIDEO" if post.post_type == "VIDEO" else "POST"
        is_public = (
            post.deleted_at is None
            and post.status == "PUBLISHED"
            and post.moderation_status == "APPROVED"
            and post.visibility == "PUBLIC"
        )
        await self._upsert_document(
            entity_type=entity_type,
            entity_id=post.id,
            owner_id=post.author_id,
            raw_text=raw,
            folded_text=folded,
            popularity_score=float(post.engagement_score),
            is_public=is_public,
            moderation_status=post.moderation_status,
        )
        await search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "trending:")

    async def index_user(self, user: User, profile: UserProfile) -> None:
        raw = (
            f"@{user.username} {profile.display_name} {user.full_name or ''} "
            f"{profile.creator_category or ''} {profile.bio}"
        )
        folded = fold_for_matching(raw)
        await self._upsert_document(
            entity_type="USER",
            entity_id=user.id,
            owner_id=user.id,
            raw_text=raw.strip(),
            folded_text=folded,
            popularity_score=float(profile.followers_count),
            is_public=(user.deleted_at is None and user.status == "ACTIVE"),
            moderation_status="APPROVED" if user.status == "ACTIVE" else user.status,
        )
        await search_cache.invalidate_prefixes("search:", "suggest:")

    async def _upsert_document(
        self,
        *,
        entity_type: str,
        entity_id: uuid.UUID,
        owner_id: uuid.UUID | None,
        raw_text: str,
        folded_text: str,
        popularity_score: float,
        is_public: bool,
        moderation_status: str,
    ) -> None:
        existing = (
            await self._session.execute(
                select(SearchDocument).where(
                    SearchDocument.entity_type == entity_type,
                    SearchDocument.entity_id == entity_id,
                )
            )
        ).scalar_one_or_none()
        tokens = list(dict.fromkeys(folded_text.split()))[:80]
        now = datetime.now(UTC)
        if existing is None:
            self._session.add(
                SearchDocument(
                    id=generate_uuid7(),
                    entity_type=entity_type,
                    entity_id=entity_id,
                    owner_id=owner_id,
                    raw_text=raw_text[:4000],
                    normalized_text=folded_text[:4000],
                    tokens_json=tokens,
                    popularity_score=popularity_score,
                    is_public=is_public,
                    moderation_status=moderation_status,
                    updated_at=now,
                )
            )
        else:
            existing.raw_text = raw_text[:4000]
            existing.normalized_text = folded_text[:4000]
            existing.tokens_json = tokens
            existing.popularity_score = popularity_score
            existing.is_public = is_public
            existing.moderation_status = moderation_status
            existing.updated_at = now
        await self._session.flush()

    async def global_search(
        self,
        *,
        q: str,
        search_type: str = "all",
        sort: str = "relevant",
        viewer_id: uuid.UUID | None = None,
        verified_only: bool = False,
        category: str | None = None,
        days: int | None = None,
        cursor: str | None = None,
        limit: int = 15,
        record_history: bool = True,
    ) -> GlobalSearchResponseOut:
        started = time.perf_counter()
        pq = process_search_query(q)
        if not pq.normalized_nfc:
            raise ValidationAppError(
                code="QUERY_TOO_SHORT", message="Vui lòng nhập từ khóa tìm kiếm."
            )

        offset = _decode_offset_cursor(cursor)
        scope_key = f"u:{viewer_id}" if viewer_id else "anon"
        cache_key = (
            f"search:{scope_key}:{search_type}:{sort}:{verified_only}:"
            f"{category or ''}:{days or 0}:{offset}:{limit}:{pq.folded}"
        )
        cached = await search_cache.get_json(cache_key)
        if cached is not None and not record_history:
            return GlobalSearchResponseOut(**cached)

        blocked = await self._users.get_blocked_user_ids(viewer_id)
        muted = await self._users.get_muted_post_author_ids(viewer_id)
        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )
        preferred_topics: set[str] = set()
        if viewer_id is not None:
            pref_row = (
                await self._session.execute(
                    select(UserInterestSetting).where(UserInterestSetting.user_id == viewer_id)
                )
            ).scalar_one_or_none()
            if pref_row is not None:
                preferred_topics = {str(t).lower() for t in (pref_row.preferred_topics_json or [])}

        users_out: list[SearchUserItemOut] = []
        posts_out: list[PostOut] = []
        videos_out: list[PostOut] = []
        images_out: list[PostOut] = []
        hashtags_out: list[HashtagOut] = []
        comments_out: list[SearchCommentItemOut] = []
        has_more = False

        if search_type in ("all", "users", "creators"):
            users_out, u_more = await self._search_users_internal(
                pq=pq,
                viewer_id=viewer_id,
                blocked=blocked,
                following_ids=following_ids,
                verified_only=verified_only,
                category=category,
                offset=offset if search_type != "all" else 0,
                limit=limit,
            )
            if search_type in ("users", "creators"):
                has_more = u_more

        if search_type in ("all", "posts", "videos", "images"):
            post_kind = (
                "VIDEO"
                if search_type == "videos"
                else ("IMAGE" if search_type == "images" else None)
            )
            matched_posts, p_more = await self._search_posts_internal(
                pq=pq,
                viewer_id=viewer_id,
                excluded_authors=blocked | muted,
                following_ids=following_ids,
                preferred_topics=preferred_topics,
                post_type=post_kind,
                sort=sort,
                days=days,
                offset=offset if search_type != "all" else 0,
                limit=limit,
            )
            if search_type == "videos":
                videos_out = matched_posts
                has_more = p_more
            elif search_type == "images":
                images_out = matched_posts
                has_more = p_more
            elif search_type == "posts":
                posts_out = matched_posts
                has_more = p_more
            else:
                posts_out = matched_posts
                videos_out = [p for p in matched_posts if p.post_type == "VIDEO"]
                images_out = [p for p in matched_posts if p.post_type in ("IMAGE", "MIXED")]

        if search_type in ("all", "hashtags"):
            hashtags_out, h_more = await self._search_hashtags_internal(
                pq=pq,
                offset=offset if search_type != "all" else 0,
                limit=limit,
            )
            if search_type == "hashtags":
                has_more = h_more

        if search_type in ("all", "comments"):
            comments_out, c_more = await self._search_comments_internal(
                pq=pq,
                excluded_authors=blocked | muted,
                following_ids=following_ids,
                viewer_id=viewer_id,
                offset=offset if search_type != "all" else 0,
                limit=limit if search_type == "comments" else min(limit, 8),
            )
            if search_type == "comments":
                has_more = c_more

        took_ms = int((time.perf_counter() - started) * 1000)
        total_found = (
            len(users_out)
            + len(posts_out)
            + len(videos_out)
            + len(images_out)
            + len(hashtags_out)
            + len(comments_out)
        )

        next_cursor = _encode_offset_cursor(offset + limit) if has_more else None
        response = GlobalSearchResponseOut(
            query=pq.normalized_nfc,
            normalized_query=pq.folded,
            search_type=search_type,
            sort=sort,
            took_ms=took_ms,
            users=users_out,
            posts=posts_out,
            videos=videos_out,
            images=images_out,
            hashtags=hashtags_out,
            comments=comments_out,
            next_cursor=next_cursor,
            has_more=has_more,
        )

        # Lưu analytics ẩn danh & lịch sử cá nhân (chỉ cho tài khoản đăng nhập)
        await self._record_search_metrics(
            pq=pq,
            search_type=search_type,
            result_count=total_found,
            latency_ms=took_ms,
            viewer_id=viewer_id if record_history and offset == 0 else None,
        )
        await search_cache.set_json(cache_key, response.model_dump(mode="json"), ttl_seconds=30)
        return response

    async def _search_users_internal(
        self,
        *,
        pq,
        viewer_id: uuid.UUID | None,
        blocked: set[uuid.UUID],
        following_ids: set[uuid.UUID],
        verified_only: bool,
        category: str | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchUserItemOut], bool]:
        stmt = (
            select(User, UserProfile, UserPrivacySetting)
            .join(UserProfile, User.id == UserProfile.user_id)
            .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
            .where(
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
                or_(UserPrivacySetting.allow_profile_discovery.is_(True), User.id == viewer_id)
                if viewer_id is not None
                else UserPrivacySetting.allow_profile_discovery.is_(True),
            )
        )
        if blocked:
            stmt = stmt.where(~User.id.in_(blocked))
        if verified_only:
            stmt = stmt.where(UserProfile.is_verified.is_(True))
        if category:
            stmt = stmt.where(UserProfile.creator_category.ilike(f"%{category.strip()}%"))

        rows = (await self._session.execute(stmt.limit(250))).all()
        follow_status_map: dict[uuid.UUID, str] = {}
        if viewer_id is not None and rows:
            f_rows = (
                await self._session.execute(
                    select(UserFollow.following_id, UserFollow.status).where(
                        UserFollow.follower_id == viewer_id
                    )
                )
            ).all()
            follow_status_map = {fid: st for fid, st in f_rows}

        scored: list[tuple[User, UserProfile, UserPrivacySetting, float]] = []
        for u, p, priv in rows:
            is_priv = (
                bool(priv.is_private_account) and u.id != viewer_id and u.id not in following_ids
            )
            sc = score_user_match(
                pq,
                user=u,
                profile=p,
                is_following=(u.id in following_ids),
                mutual_followers_count=0,
                include_private_fields=not is_priv,
            )
            if sc > 0.0:
                scored.append((u, p, priv, sc))

        scored.sort(key=lambda item: (item[3], item[1].followers_count), reverse=True)
        sliced = scored[offset : offset + limit + 1]
        has_more = len(sliced) > limit
        page = sliced[:limit]

        items: list[SearchUserItemOut] = []
        for u, p, priv, sc in page:
            is_priv = (
                bool(priv.is_private_account) and u.id != viewer_id and u.id not in following_ids
            )
            items.append(
                SearchUserItemOut(
                    id=u.id,
                    username=u.username,
                    display_name=p.display_name,
                    full_name=None if is_priv else u.full_name,
                    bio="" if is_priv else p.bio,
                    creator_category=p.creator_category,
                    avatar_url=p.avatar_url,
                    is_verified=p.is_verified,
                    followers_count=0 if is_priv else p.followers_count,
                    mutual_followers_count=0,
                    following_status=follow_status_map.get(u.id, "NONE"),  # type: ignore[arg-type]
                    relevance_score=sc,
                )
            )
        return items, has_more

    async def _search_posts_internal(
        self,
        *,
        pq,
        viewer_id: uuid.UUID | None,
        excluded_authors: set[uuid.UUID],
        following_ids: set[uuid.UUID],
        preferred_topics: set[str],
        post_type: str | None,
        sort: str,
        days: int | None,
        offset: int,
        limit: int,
    ) -> tuple[list[PostOut], bool]:
        stmt = (
            select(Post, User.username, UserProfile.display_name)
            .join(User, Post.author_id == User.id)
            .join(UserProfile, User.id == UserProfile.user_id)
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
        if post_type:
            stmt = stmt.where(Post.post_type == post_type)
        if days and days > 0:
            stmt = stmt.where(Post.published_at >= datetime.now(UTC) - timedelta(days=days))

        candidates = (
            await self._session.execute(stmt.order_by(Post.published_at.desc()).limit(240))
        ).all()
        if not candidates:
            return [], False

        post_ids = [p.id for p, _, _ in candidates]
        tag_rows = (
            await self._session.execute(
                select(PostHashtag.post_id, Hashtag.tag_normalized)
                .join(Hashtag, PostHashtag.hashtag_id == Hashtag.id)
                .where(PostHashtag.post_id.in_(post_ids))
            )
        ).all()
        tags_map: dict[uuid.UUID, list[str]] = {}
        for pid, norm in tag_rows:
            tags_map.setdefault(pid, []).append(norm)

        emb_map: dict[uuid.UUID, list[float]] = {}
        q_vec: list[float] = []
        if sort == "relevant":
            q_vec = embed_text(pq.normalized_nfc)
            emb_rows = (
                (
                    await self._session.execute(
                        select(PostEmbedding).where(PostEmbedding.post_id.in_(post_ids))
                    )
                )
                .scalars()
                .all()
            )
            emb_map = {e.post_id: list(e.vector_json) for e in emb_rows}

        matched: list[tuple[Post, float]] = []
        for post, uname, dname in candidates:
            sim = cosine_similarity(q_vec, emb_map[post.id]) if post.id in emb_map else 0.0
            sc = score_post_match(
                pq,
                post=post,
                hashtag_norms=tags_map.get(post.id, []),
                creator_username=uname,
                creator_display_name=dname,
                is_following_author=(post.author_id in following_ids),
                preferred_topics=preferred_topics,
                similarity_bonus=sim if sim >= 0.35 else 0.0,
            )
            if sc > 0.0:
                matched.append((post, sc))

        if sort == "recent":
            matched.sort(key=lambda item: item[0].published_at, reverse=True)
        elif sort == "viewed":
            matched.sort(key=lambda item: (item[0].views_count, item[1]), reverse=True)
        elif sort == "liked":
            matched.sort(key=lambda item: (item[0].likes_count, item[1]), reverse=True)
        else:
            matched.sort(key=lambda item: item[1], reverse=True)

        sliced = matched[offset : offset + limit + 1]
        has_more = len(sliced) > limit
        hydrated = await self._feed._hydrate_posts([p for p, _ in sliced[:limit]], viewer_id)
        return hydrated, has_more

    async def _search_hashtags_internal(
        self, *, pq, offset: int, limit: int
    ) -> tuple[list[HashtagOut], bool]:
        rows = (await self._session.execute(select(Hashtag).limit(250))).scalars().all()
        scored: list[tuple[Hashtag, float]] = []
        for t in rows:
            sc = score_hashtag_match(pq, tag=t)
            if sc > 0.0:
                scored.append((t, sc))
        scored.sort(key=lambda item: (item[1], item[0].posts_count), reverse=True)
        sliced = scored[offset : offset + limit + 1]
        has_more = len(sliced) > limit
        return [
            HashtagOut(
                tag=t.tag_normalized,
                display_tag=t.display_tag,
                posts_count=t.posts_count,
                trend_score=t.trend_score,
            )
            for t, _ in sliced[:limit]
        ], has_more

    async def _search_comments_internal(
        self,
        *,
        pq,
        excluded_authors: set[uuid.UUID],
        following_ids: set[uuid.UUID],
        viewer_id: uuid.UUID | None,
        offset: int,
        limit: int,
    ) -> tuple[list[SearchCommentItemOut], bool]:
        stmt = (
            select(Comment, User, UserProfile)
            .join(Post, Comment.post_id == Post.id)
            .join(User, Comment.author_id == User.id)
            .join(UserProfile, User.id == UserProfile.user_id)
            .join(UserPrivacySetting, Post.author_id == UserPrivacySetting.user_id)
            .where(
                Comment.deleted_at.is_(None),
                Comment.moderation_status == "APPROVED",
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
                Post.visibility == "PUBLIC",
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
            )
        )
        if excluded_authors:
            stmt = stmt.where(
                ~Comment.author_id.in_(excluded_authors), ~Post.author_id.in_(excluded_authors)
            )
        if viewer_id is not None:
            allowed = list(following_ids | {viewer_id})
            stmt = stmt.where(
                or_(UserPrivacySetting.is_private_account.is_(False), Post.author_id.in_(allowed))
            )
        else:
            stmt = stmt.where(UserPrivacySetting.is_private_account.is_(False))

        rows = (
            await self._session.execute(stmt.order_by(Comment.created_at.desc()).limit(200))
        ).all()
        matched: list[SearchCommentItemOut] = []
        q_clean = pq.folded_no_hash
        for c, u, p in rows:
            c_fold = fold_for_matching(c.content)
            if (q_clean and q_clean in c_fold) or (
                pq.tokens and all(t in c_fold for t in pq.tokens)
            ):
                matched.append(
                    SearchCommentItemOut(
                        id=c.id,
                        post_id=c.post_id,
                        content=c.content,
                        likes_count=c.likes_count,
                        author_username=u.username,
                        author_display_name=p.display_name,
                        author_avatar_url=p.avatar_url,
                        created_at=c.created_at,
                    )
                )
        sliced = matched[offset : offset + limit + 1]
        return sliced[:limit], len(sliced) > limit

    async def _record_search_metrics(
        self,
        *,
        pq,
        search_type: str,
        result_count: int,
        latency_ms: int,
        viewer_id: uuid.UUID | None,
    ) -> None:
        now = datetime.now(UTC)
        norm = pq.folded[:120]
        if norm:
            stat = (
                await self._session.execute(
                    select(SearchQueryStat).where(SearchQueryStat.normalized_query == norm)
                )
            ).scalar_one_or_none()
            if stat is None:
                self._session.add(
                    SearchQueryStat(
                        id=generate_uuid7(),
                        normalized_query=norm,
                        display_query=pq.normalized_nfc[:120],
                        total_count=1,
                        zero_result_count=1 if result_count == 0 else 0,
                        avg_latency_ms=float(latency_ms),
                        last_searched_at=now,
                    )
                )
            else:
                prev_tot = stat.total_count
                stat.total_count += 1
                if result_count == 0:
                    stat.zero_result_count += 1
                stat.avg_latency_ms = round(
                    ((stat.avg_latency_ms * prev_tot) + latency_ms) / stat.total_count, 2
                )
                stat.last_searched_at = now

        if viewer_id is not None and len(pq.normalized_nfc) >= 2:
            # Cập nhật lịch sử riêng tư (giữ tối đa 50 bản ghi gần nhất mỗi user)
            existing_hist = (
                await self._session.execute(
                    select(SearchHistory).where(
                        SearchHistory.user_id == viewer_id,
                        SearchHistory.normalized_query == norm,
                    )
                )
            ).scalar_one_or_none()
            if existing_hist is not None:
                existing_hist.query_text = pq.normalized_nfc[:120]
                existing_hist.search_type = search_type
                existing_hist.result_count = result_count
                existing_hist.created_at = now
            else:
                self._session.add(
                    SearchHistory(
                        id=generate_uuid7(),
                        user_id=viewer_id,
                        query_text=pq.normalized_nfc[:120],
                        normalized_query=norm,
                        search_type=search_type,
                        result_count=result_count,
                        created_at=now,
                    )
                )
        await self._session.commit()

    async def get_suggestions(
        self, *, q: str, viewer_id: uuid.UUID | None, limit: int = 8
    ) -> SearchSuggestionsOut:
        pq = process_search_query(q)
        scope = f"u:{viewer_id}" if viewer_id else "anon"
        cache_key = f"suggest:{scope}:{pq.folded}:{limit}"
        cached = await search_cache.get_json(cache_key)
        if cached is not None:
            return SearchSuggestionsOut(**cached)

        blocked = await self._users.get_blocked_user_ids(viewer_id)

        recent_history: list[str] = []
        if viewer_id is not None:
            h_stmt = select(SearchHistory.query_text).where(SearchHistory.user_id == viewer_id)
            if pq.folded_no_hash:
                h_stmt = h_stmt.where(
                    SearchHistory.normalized_query.ilike(f"%{pq.folded_no_hash}%")
                )
            recent_history = list(
                (
                    await self._session.execute(
                        h_stmt.order_by(SearchHistory.created_at.desc()).limit(5)
                    )
                )
                .scalars()
                .all()
            )

        pop_stmt = select(SearchQueryStat.display_query).where(SearchQueryStat.total_count >= 1)
        if pq.folded_no_hash:
            pop_stmt = pop_stmt.where(
                SearchQueryStat.normalized_query.ilike(f"%{pq.folded_no_hash}%")
            )
        popular_queries = list(
            (
                await self._session.execute(
                    pop_stmt.order_by(SearchQueryStat.total_count.desc()).limit(5)
                )
            )
            .scalars()
            .all()
        )

        users_out: list[AutocompleteUserSuggestionOut] = []
        hashtags_out: list[AutocompleteHashtagSuggestionOut] = []
        if pq.folded_no_hash:
            u_stmt = (
                select(User, UserProfile)
                .join(UserProfile, User.id == UserProfile.user_id)
                .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
                .where(
                    User.deleted_at.is_(None),
                    User.status == "ACTIVE",
                    or_(
                        UserPrivacySetting.allow_profile_discovery.is_(True),
                        User.id == viewer_id,
                    )
                    if viewer_id is not None
                    else UserPrivacySetting.allow_profile_discovery.is_(True),
                )
            )
            if blocked:
                u_stmt = u_stmt.where(~User.id.in_(blocked))
            u_rows = (await self._session.execute(u_stmt.limit(150))).all()
            scored_u = []
            for u, p in u_rows:
                sc = score_user_match(
                    pq, user=u, profile=p, is_following=False, mutual_followers_count=0
                )
                if sc > 0.0:
                    scored_u.append((u, p, sc))
            scored_u.sort(key=lambda item: item[2], reverse=True)
            users_out = [
                AutocompleteUserSuggestionOut(
                    id=u.id,
                    username=u.username,
                    display_name=p.display_name,
                    avatar_url=p.avatar_url,
                    is_verified=p.is_verified,
                )
                for u, p, _ in scored_u[:limit]
            ]

            t_rows = (await self._session.execute(select(Hashtag).limit(150))).scalars().all()
            scored_t = []
            for t in t_rows:
                sc = score_hashtag_match(pq, tag=t)
                if sc > 0.0:
                    scored_t.append((t, sc))
            scored_t.sort(key=lambda item: item[1], reverse=True)
            hashtags_out = [
                AutocompleteHashtagSuggestionOut(
                    tag=t.tag_normalized,
                    display_tag=t.display_tag,
                    posts_count=t.posts_count,
                )
                for t, _ in scored_t[:limit]
            ]

        out = SearchSuggestionsOut(
            query=pq.normalized_nfc,
            users=users_out,
            hashtags=hashtags_out,
            recent_history=recent_history,
            popular_queries=popular_queries,
        )
        await search_cache.set_json(cache_key, out.model_dump(mode="json"), ttl_seconds=20)
        return out

    async def list_search_history(
        self, user_id: uuid.UUID, *, limit: int = 20
    ) -> list[SearchHistoryItemOut]:
        rows = (
            (
                await self._session.execute(
                    select(SearchHistory)
                    .where(SearchHistory.user_id == user_id)
                    .order_by(SearchHistory.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [
            SearchHistoryItemOut(
                id=r.id,
                query_text=r.query_text,
                search_type=r.search_type,
                result_count=r.result_count,
                created_at=r.created_at,
            )
            for r in rows
        ]

    async def delete_search_history_item(self, user_id: uuid.UUID, history_id: uuid.UUID) -> None:
        res = await self._session.execute(
            delete(SearchHistory).where(
                SearchHistory.id == history_id, SearchHistory.user_id == user_id
            )
        )
        if (res.rowcount or 0) == 0:  # type: ignore[attr-defined]
            raise NotFoundError(code="HISTORY_NOT_FOUND", message="Không tìm thấy mục lịch sử.")
        await self._session.commit()
        await search_cache.invalidate_prefixes(f"suggest:u:{user_id}:")

    async def clear_search_history(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(SearchHistory).where(SearchHistory.user_id == user_id))
        await self._session.commit()
        await search_cache.invalidate_prefixes(f"suggest:u:{user_id}:")

    async def record_click(
        self, *, user_id: uuid.UUID | None, payload: SearchClickTrackRequest
    ) -> None:
        pq = process_search_query(payload.query)
        norm = pq.folded[:120]
        self._session.add(
            SearchClickEvent(
                id=generate_uuid7(),
                user_id=user_id,
                normalized_query=norm,
                target_type=payload.target_type,
                target_id=payload.target_id,
                position=payload.position,
                from_autocomplete=payload.from_autocomplete,
            )
        )
        if norm:
            stat = (
                await self._session.execute(
                    select(SearchQueryStat).where(SearchQueryStat.normalized_query == norm)
                )
            ).scalar_one_or_none()
            if stat is not None:
                stat.click_count += 1
                if payload.from_autocomplete:
                    stat.autocomplete_count += 1
        await self._session.commit()

    async def get_hashtag_detail(
        self, tag: str, *, viewer_id: uuid.UUID | None
    ) -> HashtagDetailOut:
        norm = tag.strip().lstrip("#").lower()
        row = (
            await self._session.execute(select(Hashtag).where(Hashtag.tag_normalized == norm))
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="HASHTAG_NOT_FOUND", message=f"Không tìm thấy #{norm}.")

        is_following = False
        if viewer_id is not None:
            is_following = (
                await self._session.execute(
                    select(UserFollowedHashtag.hashtag_id).where(
                        UserFollowedHashtag.user_id == viewer_id,
                        UserFollowedHashtag.hashtag_id == row.id,
                    )
                )
            ).scalar_one_or_none() is not None

        blocked = await self._users.get_blocked_user_ids(viewer_id)
        muted = await self._users.get_muted_post_author_ids(viewer_id)
        excluded_authors = blocked | muted
        following_ids = (
            await self._users.get_following_ids(viewer_id) if viewer_id is not None else set()
        )

        # Tìm bài viết công khai hợp lệ để đồng bộ đếm bài hiển thị và hashtag liên quan
        vis_stmt = (
            select(PostHashtag.post_id)
            .join(Post, PostHashtag.post_id == Post.id)
            .join(User, Post.author_id == User.id)
            .join(UserPrivacySetting, User.id == UserPrivacySetting.user_id)
            .where(
                PostHashtag.hashtag_id == row.id,
                Post.deleted_at.is_(None),
                Post.status == "PUBLISHED",
                Post.moderation_status == "APPROVED",
                Post.visibility == "PUBLIC",
                User.deleted_at.is_(None),
                User.status == "ACTIVE",
            )
        )
        if excluded_authors:
            vis_stmt = vis_stmt.where(~Post.author_id.in_(excluded_authors))
        if viewer_id is not None:
            allowed = list(following_ids | {viewer_id})
            vis_stmt = vis_stmt.where(
                or_(UserPrivacySetting.is_private_account.is_(False), Post.author_id.in_(allowed))
            )
        else:
            vis_stmt = vis_stmt.where(UserPrivacySetting.is_private_account.is_(False))

        post_ids = list((await self._session.execute(vis_stmt.limit(200))).scalars().all())
        visible_count = (
            len(post_ids) if len(post_ids) < 200 else max(row.posts_count, len(post_ids))
        )
        related: list[HashtagOut] = []
        if post_ids:
            rel_rows = (
                await self._session.execute(
                    select(Hashtag, func.count(PostHashtag.post_id))
                    .join(PostHashtag, Hashtag.id == PostHashtag.hashtag_id)
                    .where(PostHashtag.post_id.in_(post_ids[:40]), Hashtag.id != row.id)
                    .group_by(Hashtag.id)
                    .order_by(func.count(PostHashtag.post_id).desc(), Hashtag.trend_score.desc())
                    .limit(8)
                )
            ).all()
            related = [
                HashtagOut(
                    tag=h.tag_normalized,
                    display_tag=h.display_tag,
                    posts_count=h.posts_count,
                    trend_score=h.trend_score,
                )
                for h, _ in rel_rows
            ]

        return HashtagDetailOut(
            id=row.id,
            tag=row.tag_normalized,
            display_tag=row.display_tag,
            posts_count=visible_count,
            trend_score=row.trend_score,
            is_trending=(visible_count >= 2 and row.trend_score > 0.0),
            is_following=is_following,
            related_hashtags=related,
        )

    async def toggle_follow_hashtag(
        self, user_id: uuid.UUID, tag: str, *, follow: bool
    ) -> dict[str, bool]:
        norm = tag.strip().lstrip("#").lower()
        row = (
            await self._session.execute(select(Hashtag).where(Hashtag.tag_normalized == norm))
        ).scalar_one_or_none()
        if row is None:
            raise NotFoundError(code="HASHTAG_NOT_FOUND", message=f"Không tìm thấy #{norm}.")
        existing = (
            await self._session.execute(
                select(UserFollowedHashtag).where(
                    UserFollowedHashtag.user_id == user_id,
                    UserFollowedHashtag.hashtag_id == row.id,
                )
            )
        ).scalar_one_or_none()
        if follow and existing is None:
            self._session.add(UserFollowedHashtag(user_id=user_id, hashtag_id=row.id))
        elif not follow and existing is not None:
            await self._session.delete(existing)
        await self._session.commit()
        return {"following": follow}

    async def list_followed_hashtags(self, user_id: uuid.UUID) -> list[HashtagOut]:
        rows = (
            (
                await self._session.execute(
                    select(Hashtag)
                    .join(UserFollowedHashtag, Hashtag.id == UserFollowedHashtag.hashtag_id)
                    .where(UserFollowedHashtag.user_id == user_id)
                    .order_by(UserFollowedHashtag.created_at.desc())
                )
            )
            .scalars()
            .all()
        )
        return [
            HashtagOut(
                tag=h.tag_normalized,
                display_tag=h.display_tag,
                posts_count=h.posts_count,
                trend_score=h.trend_score,
            )
            for h in rows
        ]
