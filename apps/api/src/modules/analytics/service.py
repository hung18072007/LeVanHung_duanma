from __future__ import annotations

import base64
import json
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.exceptions import ForbiddenError, NotFoundError
from modules.analytics.aggregation import (
    AnalyticsAggregationService,
    _as_utc,
    resolve_date_window,
)
from modules.analytics.cache import analytics_cache
from modules.analytics.models import (
    AnalyticsAggregationJob,
    AnalyticsEvent,
    AnalyticsIngestionError,
    ContentDailyStat,
    CreatorHourlyStat,
    PlatformDailyStat,
)
from modules.analytics.schemas import (
    AdminPlatformAnalyticsOut,
    AnalyticsAggregationJobOut,
    AnalyticsDailyPointOut,
    AnalyticsGranularity,
    AnalyticsIngestionErrorOut,
    AnalyticsRangeKey,
    AnalyticsTimeSeriesPointOut,
    ContentSortKey,
    CreatorAnalyticsSummaryV2Out,
    CreatorAudienceInsightsOut,
    CreatorContentDetailOut,
    CreatorContentItemOut,
    CreatorContentListOut,
    CreatorOverviewResponseOut,
    CreatorTimeSeriesOut,
    HourlyActivityOut,
    PlatformDailyStatOut,
    RetentionMilestoneOut,
    SurfaceBreakdownOut,
    TopContentSummaryOut,
)
from modules.creator_economy.models import CreatorDailyStat
from modules.media_pipeline.models import MediaAsset
from modules.social_feed.models import Post, PostMedia, WatchEvent
from modules.users_auth.models import UserProfile


def _encode_offset_cursor(offset: int) -> str:
    return base64.urlsafe_b64encode(json.dumps({"o": offset}).encode("utf-8")).decode("ascii")


def _decode_offset_cursor(cursor: str | None) -> int:
    if not cursor:
        return 0
    try:
        data = json.loads(base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8"))
        return max(0, int(data.get("o", 0)))
    except Exception:
        return 0


class CreatorAnalyticsQueryService:
    """Truy vấn Creator Analytics có cache Redis, kiểm tra ownership & không quét raw bừa bãi."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def _ensure_creator_window_populated(
        self, creator_id: uuid.UUID, start_dt: datetime, end_dt: datetime, *, force_refresh: bool
    ) -> None:
        if force_refresh:
            await AnalyticsAggregationService(self._session).run_creator_rollup(
                creator_id, start_dt=start_dt, end_dt=end_dt
            )
            return
        # Chỉ tự chạy rollup nếu bảng CreatorDailyStat hoàn toàn chưa có dữ liệu hôm nay cho creator
        today_utc = datetime.now(UTC).date()
        has_today = (
            await self._session.execute(
                select(CreatorDailyStat.stat_date).where(
                    CreatorDailyStat.creator_id == creator_id,
                    CreatorDailyStat.stat_date >= today_utc,
                )
            )
        ).scalar_one_or_none()
        if has_today is None:
            await AnalyticsAggregationService(self._session).run_creator_rollup(
                creator_id, start_dt=start_dt, end_dt=end_dt
            )

    async def _load_post_thumbnails(self, post_ids: list[uuid.UUID]) -> dict[uuid.UUID, str | None]:
        if not post_ids:
            return {}
        rows = (
            await self._session.execute(
                select(
                    PostMedia.post_id,
                    PostMedia.sort_order,
                    MediaAsset.thumbnail_url,
                    MediaAsset.public_url,
                )
                .join(MediaAsset, PostMedia.media_id == MediaAsset.id)
                .where(PostMedia.post_id.in_(post_ids))
                .order_by(PostMedia.sort_order.asc())
            )
        ).all()
        thumb_map: dict[uuid.UUID, str | None] = {}
        for pid, _, thumb, pub in rows:
            if pid not in thumb_map:
                thumb_map[pid] = thumb or pub
        return thumb_map

    async def get_overview(
        self,
        creator_id: uuid.UUID,
        *,
        range_key: AnalyticsRangeKey = "28d",
        start_date: date | None = None,
        end_date: date | None = None,
        tz_offset_minutes: int = 0,
        refresh: bool = False,
    ) -> CreatorOverviewResponseOut:
        start_dt, end_dt, s_date, e_date = resolve_date_window(
            range_key=range_key,
            start_date=start_date,
            end_date=end_date,
            tz_offset_minutes=tz_offset_minutes,
        )
        cache_key = (
            f"analytics:creator:{creator_id}:ov:{range_key}:{s_date}:{e_date}:{tz_offset_minutes}"
        )
        if not refresh:
            cached = await analytics_cache.get_json(cache_key)
            if cached is not None:
                return CreatorOverviewResponseOut(**cached)

        await self._ensure_creator_window_populated(
            creator_id, start_dt, end_dt, force_refresh=refresh
        )

        rows = list(
            (
                await self._session.execute(
                    select(CreatorDailyStat)
                    .where(
                        CreatorDailyStat.creator_id == creator_id,
                        CreatorDailyStat.stat_date >= s_date,
                        CreatorDailyStat.stat_date <= e_date,
                    )
                    .order_by(CreatorDailyStat.stat_date.asc())
                )
            )
            .scalars()
            .all()
        )

        views = sum(int(r.views_count) for r in rows)
        impressions = sum(int(r.impressions_count) for r in rows)
        unique_viewers = sum(int(r.unique_viewers) for r in rows)
        rewatches = sum(int(r.rewatches_count) for r in rows)
        watch_secs = sum(int(r.watch_time_seconds) for r in rows)
        likes = sum(int(r.likes_count) for r in rows)
        comments = sum(int(r.comments_count) for r in rows)
        shares = sum(int(r.shares_count) for r in rows)
        saves = sum(int(r.saves_count) for r in rows)
        followers_gained = sum(int(r.new_followers) for r in rows)
        followers_lost = sum(int(r.followers_lost) for r in rows)
        net_growth = sum(int(r.net_follower_growth) for r in rows)
        profile_visits = sum(int(r.profile_visits) for r in rows)
        published_cnt = sum(int(r.published_count) for r in rows)
        returning_viewers = sum(int(r.returning_viewers) for r in rows)
        revenue = sum(int(r.estimated_revenue_cents) for r in rows)

        total_eng = likes + comments + shares + saves
        denom = views if views > 0 else impressions
        eng_rate = round(total_eng / denom, 4) if denom > 0 else 0.0
        avg_watch_sec = round(watch_secs / views, 2) if views > 0 else 0.0
        comp_rates = [float(r.completion_rate) for r in rows if float(r.completion_rate) > 0]
        avg_completion = round(sum(comp_rates) / len(comp_rates), 4) if comp_rates else 0.0
        rewatch_rate = round(rewatches / views, 4) if views > 0 else 0.0

        top_posts_data = await self.list_content(
            creator_id,
            range_key=range_key,
            start_date=s_date,
            end_date=e_date,
            sort="views",
            limit=5,
        )

        out = CreatorOverviewResponseOut(
            range=range_key,
            start_date=s_date,
            end_date=e_date,
            timezone_offset_minutes=tz_offset_minutes,
            summary=CreatorAnalyticsSummaryV2Out(
                views=views,
                impressions=impressions,
                unique_viewers=unique_viewers,
                total_engagement=total_eng,
                watch_hours=round(watch_secs / 3600.0, 2),
                total_watch_time_sec=watch_secs,
                avg_watch_duration_sec=avg_watch_sec,
                completion_rate=avg_completion,
                rewatch_rate=rewatch_rate,
                engagement_rate=eng_rate,
                new_followers=followers_gained,
                followers_gained=followers_gained,
                followers_lost=followers_lost,
                net_follower_growth=net_growth,
                published_content_count=published_cnt,
                profile_visits=profile_visits,
                likes=likes,
                comments=comments,
                shares=shares,
                saves=saves,
                returning_viewers=returning_viewers,
                estimated_revenue_vnd=revenue,
            ),
            daily_series=[
                AnalyticsDailyPointOut(
                    stat_date=r.stat_date,
                    views_count=int(r.views_count),
                    impressions_count=int(r.impressions_count),
                    unique_viewers=int(r.unique_viewers),
                    watch_time_seconds=int(r.watch_time_seconds),
                    avg_watch_duration_ms=int(r.avg_watch_duration_ms),
                    completion_rate=float(r.completion_rate),
                    likes_count=int(r.likes_count),
                    comments_count=int(r.comments_count),
                    shares_count=int(r.shares_count),
                    saves_count=int(r.saves_count),
                    new_followers=int(r.new_followers),
                    followers_lost=int(r.followers_lost),
                    net_follower_growth=int(r.net_follower_growth),
                    profile_visits=int(r.profile_visits),
                    published_count=int(r.published_count),
                    estimated_revenue_cents=int(r.estimated_revenue_cents),
                )
                for r in rows
            ],
            top_posts=[
                TopContentSummaryOut(
                    id=item.id,
                    caption=item.caption,
                    post_type=item.post_type,
                    is_sponsored=item.is_sponsored,
                    thumbnail_url=item.thumbnail_url,
                    published_at=item.published_at,
                    impressions_count=item.impressions,
                    views_count=item.views,
                    unique_viewers=item.unique_viewers,
                    likes_count=item.likes,
                    comments_count=item.comments,
                    shares_count=item.shares,
                    saves_count=item.saves,
                    engagement_rate=item.engagement_rate,
                    avg_watch_duration_sec=item.avg_watch_duration_sec,
                )
                for item in top_posts_data.items
            ],
        )
        await analytics_cache.set_json(cache_key, out.model_dump(mode="json"), ttl_seconds=60)
        return out

    async def get_timeseries(
        self,
        creator_id: uuid.UUID,
        *,
        granularity: AnalyticsGranularity = "daily",
        range_key: AnalyticsRangeKey = "28d",
        start_date: date | None = None,
        end_date: date | None = None,
        tz_offset_minutes: int = 0,
    ) -> CreatorTimeSeriesOut:
        start_dt, end_dt, s_date, e_date = resolve_date_window(
            range_key=range_key,
            start_date=start_date,
            end_date=end_date,
            tz_offset_minutes=tz_offset_minutes,
        )
        cache_key = (
            f"analytics:creator:{creator_id}:ts:{granularity}:{s_date}:{e_date}:{tz_offset_minutes}"
        )
        cached = await analytics_cache.get_json(cache_key)
        if cached is not None:
            return CreatorTimeSeriesOut(**cached)

        await self._ensure_creator_window_populated(
            creator_id, start_dt, end_dt, force_refresh=False
        )

        points: list[AnalyticsTimeSeriesPointOut] = []
        offset_td = timedelta(minutes=tz_offset_minutes)

        if granularity == "hourly":
            rows_hr = list(
                (
                    await self._session.execute(
                        select(CreatorHourlyStat)
                        .where(
                            CreatorHourlyStat.creator_id == creator_id,
                            CreatorHourlyStat.stat_hour >= start_dt,
                            CreatorHourlyStat.stat_hour <= end_dt,
                        )
                        .order_by(CreatorHourlyStat.stat_hour.asc())
                    )
                )
                .scalars()
                .all()
            )
            for hr in rows_hr:
                local_hr = _as_utc(hr.stat_hour) + offset_td
                v = int(hr.views_count)
                eng = int(hr.engagements_count)
                denom = v if v > 0 else int(hr.impressions_count)
                points.append(
                    AnalyticsTimeSeriesPointOut(
                        bucket_key=local_hr.strftime("%Y-%m-%dT%H:00"),
                        label=local_hr.strftime("%d/%m %Hh"),
                        impressions=int(hr.impressions_count),
                        views=v,
                        unique_viewers=int(hr.unique_viewers),
                        watch_time_seconds=int(hr.watch_time_seconds),
                        likes=0,
                        comments=0,
                        shares=0,
                        saves=0,
                        engagements=eng,
                        engagement_rate=round(eng / denom, 4) if denom > 0 else 0.0,
                        followers_gained=int(hr.new_followers),
                        followers_lost=0,
                        net_follower_growth=int(hr.new_followers),
                        profile_visits=int(hr.profile_visits),
                    )
                )
        else:
            rows_d = list(
                (
                    await self._session.execute(
                        select(CreatorDailyStat)
                        .where(
                            CreatorDailyStat.creator_id == creator_id,
                            CreatorDailyStat.stat_date >= s_date,
                            CreatorDailyStat.stat_date <= e_date,
                        )
                        .order_by(CreatorDailyStat.stat_date.asc())
                    )
                )
                .scalars()
                .all()
            )
            by_date = {r.stat_date: r for r in rows_d}
            buckets: dict[str, dict[str, int]] = {}
            cur = s_date
            while cur <= e_date:
                if granularity == "weekly":
                    iso_year, iso_week, _ = cur.isocalendar()
                    b_key = f"{iso_year}-W{iso_week:02d}"
                    b_label = f"Tuần {iso_week:02d}/{iso_year}"
                elif granularity == "monthly":
                    b_key = f"{cur.year}-{cur.month:02d}"
                    b_label = f"{cur.month:02d}/{cur.year}"
                else:
                    b_key = cur.isoformat()
                    b_label = cur.strftime("%d/%m")
                if b_key not in buckets:
                    buckets[b_key] = {
                        "_label": b_label,  # type: ignore[dict-item]
                        "impressions": 0,
                        "views": 0,
                        "unique_viewers": 0,
                        "watch_time_seconds": 0,
                        "likes": 0,
                        "comments": 0,
                        "shares": 0,
                        "saves": 0,
                        "followers_gained": 0,
                        "followers_lost": 0,
                        "net_follower_growth": 0,
                        "profile_visits": 0,
                    }
                r = by_date.get(cur)
                if r is not None:
                    bk = buckets[b_key]
                    bk["impressions"] += int(r.impressions_count)
                    bk["views"] += int(r.views_count)
                    bk["unique_viewers"] += int(r.unique_viewers)
                    bk["watch_time_seconds"] += int(r.watch_time_seconds)
                    bk["likes"] += int(r.likes_count)
                    bk["comments"] += int(r.comments_count)
                    bk["shares"] += int(r.shares_count)
                    bk["saves"] += int(r.saves_count)
                    bk["followers_gained"] += int(r.new_followers)
                    bk["followers_lost"] += int(r.followers_lost)
                    bk["net_follower_growth"] += int(r.net_follower_growth)
                    bk["profile_visits"] += int(r.profile_visits)
                cur += timedelta(days=1)

            for b_key, bk in buckets.items():
                eng = bk["likes"] + bk["comments"] + bk["shares"] + bk["saves"]
                denom = bk["views"] if bk["views"] > 0 else bk["impressions"]
                points.append(
                    AnalyticsTimeSeriesPointOut(
                        bucket_key=b_key,
                        label=str(bk["_label"]),
                        impressions=bk["impressions"],
                        views=bk["views"],
                        unique_viewers=bk["unique_viewers"],
                        watch_time_seconds=bk["watch_time_seconds"],
                        likes=bk["likes"],
                        comments=bk["comments"],
                        shares=bk["shares"],
                        saves=bk["saves"],
                        engagements=eng,
                        engagement_rate=round(eng / denom, 4) if denom > 0 else 0.0,
                        followers_gained=bk["followers_gained"],
                        followers_lost=bk["followers_lost"],
                        net_follower_growth=bk["net_follower_growth"],
                        profile_visits=bk["profile_visits"],
                    )
                )

        out = CreatorTimeSeriesOut(
            granularity=granularity,
            range_key=range_key,
            start_date=s_date,
            end_date=e_date,
            timezone_offset_minutes=tz_offset_minutes,
            points=points,
        )
        await analytics_cache.set_json(cache_key, out.model_dump(mode="json"), ttl_seconds=60)
        return out

    async def list_content(
        self,
        creator_id: uuid.UUID,
        *,
        range_key: AnalyticsRangeKey = "28d",
        start_date: date | None = None,
        end_date: date | None = None,
        post_type: str | None = None,
        sort: ContentSortKey = "views",
        q: str | None = None,
        cursor: str | None = None,
        limit: int = 20,
    ) -> CreatorContentListOut:
        start_dt, end_dt, s_date, e_date = resolve_date_window(
            range_key=range_key, start_date=start_date, end_date=end_date
        )
        await self._ensure_creator_window_populated(
            creator_id, start_dt, end_dt, force_refresh=False
        )

        stmt = select(Post).where(Post.author_id == creator_id, Post.deleted_at.is_(None))
        if post_type in ("VIDEO", "IMAGE", "TEXT", "MIXED"):
            stmt = stmt.where(Post.post_type == post_type)
        if q and q.strip():
            stmt = stmt.where(Post.caption.ilike(f"%{q.strip()[:80]}%"))
        posts = list(
            (await self._session.execute(stmt.order_by(Post.published_at.desc()).limit(300)))
            .scalars()
            .all()
        )
        if not posts:
            return CreatorContentListOut(
                items=[],
                total_count=0,
                has_more=False,
                next_cursor=None,
                sort=sort,
                post_type=post_type,
            )

        post_ids = [p.id for p in posts]
        thumbs = await self._load_post_thumbnails(post_ids)

        stat_rows = (
            await self._session.execute(
                select(
                    ContentDailyStat.content_id,
                    func.coalesce(func.sum(ContentDailyStat.impressions_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.views_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.unique_viewers), 0),
                    func.coalesce(func.sum(ContentDailyStat.rewatches_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.watch_time_seconds), 0),
                    func.coalesce(func.avg(ContentDailyStat.completion_rate), 0.0),
                    func.coalesce(func.sum(ContentDailyStat.likes_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.comments_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.shares_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.saves_count), 0),
                    func.coalesce(func.sum(ContentDailyStat.clicks_count), 0),
                )
                .where(
                    ContentDailyStat.content_id.in_(post_ids),
                    ContentDailyStat.stat_date >= s_date,
                    ContentDailyStat.stat_date <= e_date,
                )
                .group_by(ContentDailyStat.content_id)
            )
        ).all()
        by_cid: dict[uuid.UUID, tuple[Any, ...]] = {row[0]: row for row in stat_rows}

        # Recent 7d growth views inside window
        growth_since = max(s_date, e_date - timedelta(days=6))
        growth_rows = (
            await self._session.execute(
                select(
                    ContentDailyStat.content_id,
                    func.coalesce(func.sum(ContentDailyStat.views_count), 0),
                )
                .where(
                    ContentDailyStat.content_id.in_(post_ids),
                    ContentDailyStat.stat_date >= growth_since,
                    ContentDailyStat.stat_date <= e_date,
                )
                .group_by(ContentDailyStat.content_id)
            )
        ).all()
        growth_by_cid = {cid: int(gv) for cid, gv in growth_rows}

        items: list[CreatorContentItemOut] = []
        for p in posts:
            st = by_cid.get(p.id)
            if st is not None:
                imp = int(st[1])
                views = max(
                    int(st[2]),
                    int(p.views_count)
                    if s_date <= _as_utc(p.published_at).date() <= e_date
                    else int(st[2]),
                )
                uniq = max(int(st[3]), 1 if views > 0 and int(st[3]) == 0 else int(st[3]))
                rewatch = int(st[4])
                watch_sec = int(st[5])
                comp = round(float(st[6]), 4)
                likes = int(st[7]) or int(p.likes_count)
                comments = int(st[8]) or int(p.comments_count)
                shares = int(st[9]) or int(p.shares_count)
                saves = int(st[10]) or int(p.bookmarks_count)
                clicks = int(st[11])
            else:
                imp = 0
                views = int(p.views_count)
                uniq = views
                rewatch = 0
                watch_sec = 0
                comp = 0.0
                likes = int(p.likes_count)
                comments = int(p.comments_count)
                shares = int(p.shares_count)
                saves = int(p.bookmarks_count)
                clicks = 0

            tot_eng = likes + comments + shares + saves
            denom = views if views > 0 else imp
            eng_rate = round(tot_eng / denom, 4) if denom > 0 else 0.0
            avg_watch_sec = round(watch_sec / views, 2) if views > 0 else 0.0
            rewatch_rate = round(rewatch / views, 4) if views > 0 else 0.0
            items.append(
                CreatorContentItemOut(
                    id=p.id,
                    post_type=p.post_type,
                    caption=p.caption,
                    thumbnail_url=thumbs.get(p.id),
                    published_at=p.published_at,
                    is_sponsored=bool(p.is_sponsored),
                    impressions=imp,
                    views=views,
                    unique_viewers=uniq,
                    rewatches=rewatch,
                    rewatch_rate=rewatch_rate,
                    watch_time_seconds=watch_sec,
                    avg_watch_duration_sec=avg_watch_sec,
                    completion_rate=comp,
                    likes=likes,
                    comments=comments,
                    shares=shares,
                    saves=saves,
                    clicks=clicks,
                    total_engagement=tot_eng,
                    engagement_rate=eng_rate,
                    growth_views=growth_by_cid.get(p.id, 0),
                )
            )

        if sort == "engagement":
            items.sort(key=lambda x: (x.total_engagement, x.engagement_rate), reverse=True)
        elif sort == "watch_time":
            items.sort(key=lambda x: (x.watch_time_seconds, x.avg_watch_duration_sec), reverse=True)
        elif sort == "growth":
            items.sort(key=lambda x: (x.growth_views, x.views), reverse=True)
        elif sort == "underperforming":
            # Chỉ xếp hạng trên các bài đã xuất bản (không bịa thiếu dữ liệu)
            items.sort(key=lambda x: (x.views, x.total_engagement, x.published_at))
        else:
            items.sort(key=lambda x: (x.views, x.total_engagement), reverse=True)

        offset = _decode_offset_cursor(cursor)
        total_cnt = len(items)
        page_slice = items[offset : offset + limit + 1]
        has_more = len(page_slice) > limit
        page = page_slice[:limit]
        next_cur = _encode_offset_cursor(offset + limit) if has_more else None
        return CreatorContentListOut(
            items=page,
            total_count=total_cnt,
            has_more=has_more,
            next_cursor=next_cur,
            sort=sort,
            post_type=post_type,
        )

    async def get_content_detail(
        self,
        creator_id: uuid.UUID,
        content_id: uuid.UUID,
        *,
        range_key: AnalyticsRangeKey = "28d",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> CreatorContentDetailOut:
        post = (
            await self._session.execute(
                select(Post).where(Post.id == content_id, Post.deleted_at.is_(None))
            )
        ).scalar_one_or_none()
        if post is None:
            raise NotFoundError(code="CONTENT_NOT_FOUND", message="Không tìm thấy nội dung.")
        if post.author_id != creator_id:
            raise ForbiddenError(
                code="FORBIDDEN_ANALYTICS_ACCESS",
                message="Bạn chỉ có quyền xem thống kê nội dung thuộc sở hữu của mình.",
            )

        start_dt, end_dt, s_date, e_date = resolve_date_window(
            range_key=range_key, start_date=start_date, end_date=end_date
        )
        await self._ensure_creator_window_populated(
            creator_id, start_dt, end_dt, force_refresh=False
        )

        listed = await self.list_content(
            creator_id, range_key=range_key, start_date=s_date, end_date=e_date, limit=300
        )
        item = next((i for i in listed.items if i.id == content_id), None)
        if item is None:
            thumbs = await self._load_post_thumbnails([post.id])
            eng = int(
                post.likes_count + post.comments_count + post.shares_count + post.bookmarks_count
            )
            item = CreatorContentItemOut(
                id=post.id,
                post_type=post.post_type,
                caption=post.caption,
                thumbnail_url=thumbs.get(post.id),
                published_at=post.published_at,
                is_sponsored=bool(post.is_sponsored),
                impressions=0,
                views=int(post.views_count),
                unique_viewers=int(post.views_count),
                rewatches=0,
                rewatch_rate=0.0,
                watch_time_seconds=0,
                avg_watch_duration_sec=0.0,
                completion_rate=0.0,
                likes=int(post.likes_count),
                comments=int(post.comments_count),
                shares=int(post.shares_count),
                saves=int(post.bookmarks_count),
                clicks=0,
                total_engagement=eng,
                engagement_rate=round(eng / post.views_count, 4) if post.views_count > 0 else 0.0,
            )

        cd_rows = list(
            (
                await self._session.execute(
                    select(ContentDailyStat)
                    .where(
                        ContentDailyStat.content_id == content_id,
                        ContentDailyStat.stat_date >= s_date,
                        ContentDailyStat.stat_date <= e_date,
                    )
                    .order_by(ContentDailyStat.stat_date.asc())
                )
            )
            .scalars()
            .all()
        )
        daily_series = [
            AnalyticsTimeSeriesPointOut(
                bucket_key=r.stat_date.isoformat(),
                label=r.stat_date.strftime("%d/%m"),
                impressions=int(r.impressions_count),
                views=int(r.views_count),
                unique_viewers=int(r.unique_viewers),
                watch_time_seconds=int(r.watch_time_seconds),
                likes=int(r.likes_count),
                comments=int(r.comments_count),
                shares=int(r.shares_count),
                saves=int(r.saves_count),
                engagements=int(r.likes_count + r.comments_count + r.shares_count + r.saves_count),
                engagement_rate=round(
                    (r.likes_count + r.comments_count + r.shares_count + r.saves_count)
                    / (r.views_count or 1),
                    4,
                )
                if (r.views_count or 0) > 0
                else 0.0,
                followers_gained=0,
                followers_lost=0,
                net_follower_growth=0,
                profile_visits=0,
            )
            for r in cd_rows
        ]

        q1 = sum(int(r.retention_q1_count) for r in cd_rows)
        q2 = sum(int(r.retention_q2_count) for r in cd_rows)
        q3 = sum(int(r.retention_q3_count) for r in cd_rows)
        q4 = sum(int(r.retention_q4_count) for r in cd_rows)
        base_ret = max(1, item.views, q1) if (q1 > 0 or q2 > 0 or q3 > 0 or q4 > 0) else 0
        retention_milestones = (
            [
                RetentionMilestoneOut(
                    label="0-25%", viewers_count=q1, retention_pct=round((q1 / base_ret) * 100, 1)
                ),
                RetentionMilestoneOut(
                    label="25-50%", viewers_count=q2, retention_pct=round((q2 / base_ret) * 100, 1)
                ),
                RetentionMilestoneOut(
                    label="50-75%", viewers_count=q3, retention_pct=round((q3 / base_ret) * 100, 1)
                ),
                RetentionMilestoneOut(
                    label="75-100%", viewers_count=q4, retention_pct=round((q4 / base_ret) * 100, 1)
                ),
            ]
            if base_ret > 0
            else []
        )

        # Surface breakdown (tổng hợp ẩn danh theo surface, không bao gồm danh tính người xem)
        surf_rows = (
            await self._session.execute(
                select(
                    AnalyticsEvent.surface,
                    AnalyticsEvent.event_type,
                    AnalyticsEvent.is_valid_view,
                    func.count(AnalyticsEvent.id),
                )
                .where(
                    AnalyticsEvent.content_id == content_id,
                    AnalyticsEvent.occurred_at >= start_dt,
                    AnalyticsEvent.occurred_at <= end_dt,
                    AnalyticsEvent.event_type.in_(("CONTENT_VIEW", "CONTENT_IMPRESSION")),
                )
                .group_by(
                    AnalyticsEvent.surface,
                    AnalyticsEvent.event_type,
                    AnalyticsEvent.is_valid_view,
                )
            )
        ).all()
        surf_map: dict[str, dict[str, int]] = {}
        for surf, ev_type, valid_v, cnt in surf_rows:
            b = surf_map.setdefault(surf, {"views": 0, "impressions": 0})
            if ev_type == "CONTENT_VIEW" and valid_v:
                b["views"] += int(cnt)
            elif ev_type == "CONTENT_IMPRESSION":
                b["impressions"] += int(cnt)
        if not surf_map:
            for surf_w, cnt_w in (
                await self._session.execute(
                    select(WatchEvent.source_feed, func.count(WatchEvent.id))
                    .where(
                        WatchEvent.post_id == content_id,
                        WatchEvent.watch_duration_ms >= 3000,
                        WatchEvent.watched_at >= start_dt,
                        WatchEvent.watched_at <= end_dt,
                    )
                    .group_by(WatchEvent.source_feed)
                )
            ).all():
                surf_map[surf_w] = {"views": int(cnt_w), "impressions": 0}

        surface_breakdown = [
            SurfaceBreakdownOut(surface=k, views=v["views"], impressions=v["impressions"])
            for k, v in sorted(surf_map.items(), key=lambda x: x[1]["views"], reverse=True)
        ]

        note = None
        if post.post_type == "VIDEO" and not retention_milestones:
            note = (
                "Chưa đủ dữ liệu completion từ trình phát video "
                "để hiển thị biểu đồ giữ chân theo mốc."
            )

        return CreatorContentDetailOut(
            content=item,
            daily_series=daily_series,
            retention_milestones=retention_milestones,
            surface_breakdown=surface_breakdown,
            data_availability_note=note,
        )

    async def get_audience_insights(
        self,
        creator_id: uuid.UUID,
        *,
        range_key: AnalyticsRangeKey = "28d",
        start_date: date | None = None,
        end_date: date | None = None,
        tz_offset_minutes: int = 0,
    ) -> CreatorAudienceInsightsOut:
        start_dt, end_dt, s_date, e_date = resolve_date_window(
            range_key=range_key,
            start_date=start_date,
            end_date=end_date,
            tz_offset_minutes=tz_offset_minutes,
        )
        overview = await self.get_overview(
            creator_id,
            range_key=range_key,
            start_date=s_date,
            end_date=e_date,
            tz_offset_minutes=tz_offset_minutes,
        )
        ts = await self.get_timeseries(
            creator_id,
            granularity="daily",
            range_key=range_key,
            start_date=s_date,
            end_date=e_date,
            tz_offset_minutes=tz_offset_minutes,
        )
        profile = (
            await self._session.execute(
                select(UserProfile).where(UserProfile.user_id == creator_id)
            )
        ).scalar_one_or_none()

        hr_rows = list(
            (
                await self._session.execute(
                    select(CreatorHourlyStat).where(
                        CreatorHourlyStat.creator_id == creator_id,
                        CreatorHourlyStat.stat_hour >= start_dt,
                        CreatorHourlyStat.stat_hour <= end_dt,
                    )
                )
            )
            .scalars()
            .all()
        )
        by_hour = {h: {"views": 0, "engagements": 0, "visits": 0} for h in range(24)}
        offset_td = timedelta(minutes=tz_offset_minutes)
        for row in hr_rows:
            local_h = (_as_utc(row.stat_hour) + offset_td).hour
            by_hour[local_h]["views"] += int(row.views_count)
            by_hour[local_h]["engagements"] += int(row.engagements_count)
            by_hour[local_h]["visits"] += int(row.profile_visits)

        hourly_activity = [
            HourlyActivityOut(
                hour_utc=h,
                label=f"{h:02d}:00",
                views=by_hour[h]["views"],
                engagements=by_hour[h]["engagements"],
                profile_visits=by_hour[h]["visits"],
            )
            for h in range(24)
        ]

        top_content = await self.list_content(
            creator_id,
            range_key=range_key,
            start_date=s_date,
            end_date=e_date,
            sort="views",
            limit=5,
        )
        ret = overview.summary.returning_viewers
        new_v = max(0, overview.summary.unique_viewers - ret)
        return CreatorAudienceInsightsOut(
            range_key=range_key,
            start_date=s_date,
            end_date=e_date,
            followers_gained=overview.summary.followers_gained,
            followers_lost=overview.summary.followers_lost,
            net_follower_growth=overview.summary.net_follower_growth,
            total_followers=int(profile.followers_count) if profile else 0,
            returning_viewers=ret,
            new_viewers=new_v,
            hourly_activity=hourly_activity,
            follower_growth_series=ts.points,
            top_performing_content=top_content.items,
            privacy_notice=(
                "Vì quyền riêng tư khán giả, VYRO không thu thập hay suy đoán tuổi, giới tính, "
                "vị trí hoặc danh tính người xem đơn lẻ."
            ),
        )


class AdminAnalyticsService:
    """Thống kê cấp nền tảng cho Admin (DAU/WAU/MAU, Volume, Errors & Jobs)."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_platform_overview(
        self, *, days: int = 14, refresh: bool = False
    ) -> AdminPlatformAnalyticsOut:
        cache_key = f"analytics:admin:overview:{days}"
        if not refresh:
            cached = await analytics_cache.get_json(cache_key)
            if cached is not None:
                return AdminPlatformAnalyticsOut(**cached)

        today_d = datetime.now(UTC).date()
        since_d = today_d - timedelta(days=max(1, days) - 1)
        has_today = (
            await self._session.execute(
                select(PlatformDailyStat.stat_date).where(PlatformDailyStat.stat_date == today_d)
            )
        ).scalar_one_or_none()
        if refresh or has_today is None:
            await AnalyticsAggregationService(self._session).run_platform_rollup(days=days)

        daily_rows = list(
            (
                await self._session.execute(
                    select(PlatformDailyStat)
                    .where(PlatformDailyStat.stat_date >= since_d)
                    .order_by(PlatformDailyStat.stat_date.asc())
                )
            )
            .scalars()
            .all()
        )
        latest = daily_rows[-1] if daily_rows else None

        err_rows = list(
            (
                await self._session.execute(
                    select(AnalyticsIngestionError)
                    .order_by(AnalyticsIngestionError.created_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        job_rows = list(
            (
                await self._session.execute(
                    select(AnalyticsAggregationJob)
                    .order_by(AnalyticsAggregationJob.started_at.desc())
                    .limit(20)
                )
            )
            .scalars()
            .all()
        )
        failed_jobs_count = int(
            (
                await self._session.execute(
                    select(func.count(AnalyticsAggregationJob.id)).where(
                        AnalyticsAggregationJob.status == "FAILED"
                    )
                )
            ).scalar_one()
        )

        out = AdminPlatformAnalyticsOut(
            dau=int(latest.dau) if latest else 0,
            wau=int(latest.wau) if latest else 0,
            mau=int(latest.mau) if latest else 0,
            published_volume=sum(int(r.published_count) for r in daily_rows),
            views_volume=sum(int(r.views_count) for r in daily_rows),
            impressions_volume=sum(int(r.impressions_count) for r in daily_rows),
            engagement_volume=sum(int(r.engagements_count) for r in daily_rows),
            ingestion_errors_count=sum(int(r.ingestion_errors_count) for r in daily_rows),
            failed_jobs_count=failed_jobs_count,
            daily_series=[
                PlatformDailyStatOut(
                    stat_date=r.stat_date,
                    dau=int(r.dau),
                    wau=int(r.wau),
                    mau=int(r.mau),
                    published_count=int(r.published_count),
                    impressions_count=int(r.impressions_count),
                    views_count=int(r.views_count),
                    engagements_count=int(r.engagements_count),
                    ingestion_errors_count=int(r.ingestion_errors_count),
                )
                for r in daily_rows
            ],
            recent_errors=[
                AnalyticsIngestionErrorOut(
                    id=e.id,
                    event_type=e.event_type,
                    error_code=e.error_code,
                    reason=e.reason,
                    surface=e.surface,
                    created_at=e.created_at,
                )
                for e in err_rows
            ],
            recent_jobs=[AnalyticsAggregationJobService_to_out(j) for j in job_rows],
        )
        await analytics_cache.set_json(cache_key, out.model_dump(mode="json"), ttl_seconds=60)
        return out

    async def list_jobs(self, *, limit: int = 30) -> list[AnalyticsAggregationJobOut]:
        rows = list(
            (
                await self._session.execute(
                    select(AnalyticsAggregationJob)
                    .order_by(AnalyticsAggregationJob.started_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [AnalyticsAggregationJobService_to_out(j) for j in rows]


def AnalyticsAggregationJobService_to_out(
    row: AnalyticsAggregationJob,
) -> AnalyticsAggregationJobOut:
    return AnalyticsAggregationJobOut(
        id=row.id,
        job_type=row.job_type,
        scope_key=row.scope_key,
        status=row.status,
        attempts=row.attempts,
        max_attempts=row.max_attempts,
        records_processed=row.records_processed,
        error_message=row.error_message,
        started_at=row.started_at,
        completed_at=row.completed_at,
        next_retry_at=row.next_retry_at,
    )
