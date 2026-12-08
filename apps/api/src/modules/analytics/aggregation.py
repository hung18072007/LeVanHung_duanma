from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.exceptions import ValidationAppError
from modules.analytics.cache import analytics_cache
from modules.analytics.models import (
    AnalyticsAggregationJob,
    AnalyticsEvent,
    AnalyticsIngestionError,
    ContentDailyStat,
    CreatorHourlyStat,
    PlatformDailyStat,
)
from modules.analytics.schemas import AnalyticsAggregationJobOut, AnalyticsRangeKey
from modules.creator_economy.models import CreatorDailyStat, WalletLedgerEntry
from modules.social_feed.models import Comment, Post, PostBookmark, PostLike, PostShare, WatchEvent
from modules.users_auth.models import AuthSession, UserFollow


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=UTC)


def resolve_date_window(
    *,
    range_key: AnalyticsRangeKey = "28d",
    start_date: date | None = None,
    end_date: date | None = None,
    tz_offset_minutes: int = 0,
) -> tuple[datetime, datetime, date, date]:
    """Chuyển đổi filter + timezone hiển thị sang khoảng thời gian UTC nhất quán."""
    if tz_offset_minutes < -720 or tz_offset_minutes > 840:
        raise ValidationAppError(
            code="INVALID_TIMEZONE",
            message="Timezone offset phải nằm trong khoảng -720 đến +840 phút.",
        )
    offset_td = timedelta(minutes=tz_offset_minutes)
    local_today = (datetime.now(UTC) + offset_td).date()

    preset_days = {"7d": 7, "28d": 28, "30d": 30, "90d": 90, "12m": 365}
    if range_key == "custom" or (start_date is not None and end_date is not None):
        if start_date is None or end_date is None:
            raise ValidationAppError(
                code="INVALID_DATE_RANGE",
                message="Chế độ custom yêu cầu đủ start_date và end_date.",
            )
        if start_date > end_date:
            raise ValidationAppError(
                code="INVALID_DATE_RANGE",
                message="start_date không thể lớn hơn end_date.",
            )
        if (end_date - start_date).days > 366:
            raise ValidationAppError(
                code="DATE_RANGE_TOO_LARGE",
                message="Khoảng thời gian tối đa cho phép là 366 ngày.",
            )
        s_date, e_date = start_date, end_date
    else:
        span = preset_days.get(range_key, 28)
        e_date = local_today
        s_date = local_today - timedelta(days=span - 1)

    start_local = datetime(s_date.year, s_date.month, s_date.day, 0, 0, 0, tzinfo=UTC)
    end_local = datetime(e_date.year, e_date.month, e_date.day, 23, 59, 59, 999999, tzinfo=UTC)
    return start_local - offset_td, end_local - offset_td, s_date, e_date


class AnalyticsAggregationService:
    """Service tổng hợp dữ liệu Creator (Daily, Hourly, Content-level) & Admin Platform."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @staticmethod
    def _to_job_out(row: AnalyticsAggregationJob) -> AnalyticsAggregationJobOut:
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

    async def run_creator_rollup(
        self,
        creator_id: uuid.UUID,
        *,
        days: int = 30,
        start_dt: datetime | None = None,
        end_dt: datetime | None = None,
        attempts: int = 1,
        max_attempts: int = 3,
    ) -> AnalyticsAggregationJobOut:
        """Tổng hợp idempotent theo CreatorDailyStat, CreatorHourlyStat & ContentDailyStat."""
        now = datetime.now(UTC)
        since_dt = start_dt or (now - timedelta(days=max(1, days) - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        until_dt = end_dt or now
        scope_key = (
            f"creator:{creator_id}:{since_dt.date().isoformat()}:{until_dt.date().isoformat()}"
        )
        job = AnalyticsAggregationJob(
            id=generate_uuid7(),
            job_type="CREATOR_ROLLUP",
            scope_key=scope_key[:120],
            status="RUNNING",
            attempts=attempts,
            max_attempts=max_attempts,
            started_at=now,
        )
        self._session.add(job)
        await self._session.flush()

        try:
            processed = await self._execute_creator_rollup_core(
                creator_id=creator_id, since_dt=since_dt, until_dt=until_dt
            )
            job.status = "COMPLETED"
            job.records_processed = processed
            job.completed_at = datetime.now(UTC)
            await self._session.commit()
            await analytics_cache.invalidate_prefixes(f"analytics:creator:{creator_id}:")
            return self._to_job_out(job)
        except Exception as exc:
            job.error_message = str(exc)[:500]
            if attempts < max_attempts:
                backoff_secs = (2**attempts) * 30
                job.status = "RETRY_SCHEDULED"
                job.next_retry_at = datetime.now(UTC) + timedelta(seconds=backoff_secs)
            else:
                job.status = "FAILED"
                job.completed_at = datetime.now(UTC)
            await self._session.commit()
            raise

    async def _execute_creator_rollup_core(
        self,
        *,
        creator_id: uuid.UUID,
        since_dt: datetime,
        until_dt: datetime,
    ) -> int:
        posts = list(
            (
                await self._session.execute(
                    select(Post).where(Post.author_id == creator_id, Post.deleted_at.is_(None))
                )
            )
            .scalars()
            .all()
        )
        post_ids = [p.id for p in posts]
        post_by_id = {p.id: p for p in posts}

        an_events = list(
            (
                await self._session.execute(
                    select(AnalyticsEvent).where(
                        AnalyticsEvent.creator_id == creator_id,
                        AnalyticsEvent.occurred_at >= since_dt,
                        AnalyticsEvent.occurred_at <= until_dt,
                    )
                )
            )
            .scalars()
            .all()
        )
        watch_rows = (
            list(
                (
                    await self._session.execute(
                        select(WatchEvent).where(
                            WatchEvent.post_id.in_(post_ids),
                            WatchEvent.watched_at >= since_dt,
                            WatchEvent.watched_at <= until_dt,
                        )
                    )
                )
                .scalars()
                .all()
            )
            if post_ids
            else []
        )
        like_rows = (
            list(
                (
                    await self._session.execute(
                        select(PostLike.post_id, PostLike.created_at).where(
                            PostLike.post_id.in_(post_ids),
                            PostLike.created_at >= since_dt,
                            PostLike.created_at <= until_dt,
                        )
                    )
                ).all()
            )
            if post_ids
            else []
        )
        comment_rows = (
            list(
                (
                    await self._session.execute(
                        select(Comment.post_id, Comment.created_at).where(
                            Comment.post_id.in_(post_ids),
                            Comment.deleted_at.is_(None),
                            Comment.created_at >= since_dt,
                            Comment.created_at <= until_dt,
                        )
                    )
                ).all()
            )
            if post_ids
            else []
        )
        share_rows = (
            list(
                (
                    await self._session.execute(
                        select(PostShare.post_id, PostShare.created_at).where(
                            PostShare.post_id.in_(post_ids),
                            PostShare.created_at >= since_dt,
                            PostShare.created_at <= until_dt,
                        )
                    )
                ).all()
            )
            if post_ids
            else []
        )
        save_rows = (
            list(
                (
                    await self._session.execute(
                        select(PostBookmark.post_id, PostBookmark.created_at).where(
                            PostBookmark.post_id.in_(post_ids),
                            PostBookmark.created_at >= since_dt,
                            PostBookmark.created_at <= until_dt,
                        )
                    )
                ).all()
            )
            if post_ids
            else []
        )
        follow_rows = list(
            (
                await self._session.execute(
                    select(UserFollow.created_at).where(
                        UserFollow.following_id == creator_id,
                        UserFollow.status == "ACCEPTED",
                        UserFollow.created_at >= since_dt,
                        UserFollow.created_at <= until_dt,
                    )
                )
            )
            .scalars()
            .all()
        )
        ledger_rows = list(
            (
                await self._session.execute(
                    select(WalletLedgerEntry).where(
                        WalletLedgerEntry.wallet_user_id == creator_id,
                        WalletLedgerEntry.entry_type.in_(
                            ("GIFT_IN", "SUBSCRIPTION_IN", "AD_SHARE")
                        ),
                        WalletLedgerEntry.created_at >= since_dt,
                        WalletLedgerEntry.created_at <= until_dt,
                    )
                )
            )
            .scalars()
            .all()
        )

        # Daily / Hourly / Content aggregation buckets
        daily: dict[date, dict[str, Any]] = {}
        hourly: dict[datetime, dict[str, Any]] = {}
        content_daily: dict[tuple[uuid.UUID, date], dict[str, Any]] = {}

        def _d(dt_val: date) -> dict[str, Any]:
            if dt_val not in daily:
                daily[dt_val] = {
                    "impressions": 0,
                    "views": 0,
                    "viewers": set(),
                    "rewatches": 0,
                    "watch_ms": 0,
                    "comp_sum": 0.0,
                    "comp_cnt": 0,
                    "likes": 0,
                    "comments": 0,
                    "shares": 0,
                    "saves": 0,
                    "new_followers": 0,
                    "followers_lost": 0,
                    "profile_visits": 0,
                    "published": 0,
                    "revenue": 0,
                    "seen_views": set(),
                }
            return daily[dt_val]

        def _h(dt_val: datetime) -> dict[str, Any]:
            hr = _as_utc(dt_val).replace(minute=0, second=0, microsecond=0)
            if hr not in hourly:
                hourly[hr] = {
                    "impressions": 0,
                    "views": 0,
                    "viewers": set(),
                    "watch_ms": 0,
                    "engagements": 0,
                    "profile_visits": 0,
                    "new_followers": 0,
                    "seen_views": set(),
                }
            return hourly[hr]

        def _cd(cid: uuid.UUID, d_val: date) -> dict[str, Any]:
            k = (cid, d_val)
            if k not in content_daily:
                content_daily[k] = {
                    "impressions": 0,
                    "views": 0,
                    "viewers": set(),
                    "rewatches": 0,
                    "watch_ms": 0,
                    "comp_sum": 0.0,
                    "comp_cnt": 0,
                    "likes": 0,
                    "comments": 0,
                    "shares": 0,
                    "saves": 0,
                    "clicks": 0,
                    "q1": 0,
                    "q2": 0,
                    "q3": 0,
                    "q4": 0,
                    "seen_views": set(),
                }
            return content_daily[k]

        prior_viewers: set[str] = set()
        for cid_p in post_ids:
            p_obj = post_by_id[cid_p]
            pub_utc = _as_utc(p_obj.published_at)
            if since_dt <= pub_utc <= until_dt:
                _d(pub_utc.date())["published"] += 1

        # 1. Process raw AnalyticsEvents
        for ev in an_events:
            ts = _as_utc(ev.occurred_at)
            d_val = ts.date()
            dbkt = _d(d_val)
            hbkt = _h(ts)
            viewer_key = str(ev.user_id) if ev.user_id else ev.session_id
            cbkt = (
                _cd(ev.content_id, d_val) if ev.content_id and ev.content_id in post_by_id else None
            )

            if ev.event_type == "CONTENT_IMPRESSION":
                dbkt["impressions"] += 1
                hbkt["impressions"] += 1
                if cbkt is not None:
                    cbkt["impressions"] += 1
            elif ev.event_type == "CONTENT_VIEW" and ev.is_valid_view:
                v_dedup = (ev.content_id or creator_id, viewer_key)
                if v_dedup not in dbkt["seen_views"]:
                    dbkt["seen_views"].add(v_dedup)
                    dbkt["views"] += 1
                    dbkt["viewers"].add(viewer_key)
                if v_dedup not in hbkt["seen_views"]:
                    hbkt["seen_views"].add(v_dedup)
                    hbkt["views"] += 1
                    hbkt["viewers"].add(viewer_key)
                if cbkt is not None and viewer_key not in cbkt["seen_views"]:
                    cbkt["seen_views"].add(viewer_key)
                    cbkt["views"] += 1
                    cbkt["viewers"].add(viewer_key)
                prior_viewers.add(viewer_key)
            elif ev.event_type == "VIDEO_REWATCH":
                dbkt["rewatches"] += 1
                if cbkt is not None:
                    cbkt["rewatches"] += 1
            elif ev.event_type in ("VIDEO_WATCH_DURATION", "VIDEO_COMPLETION", "VIDEO_PLAY"):
                ms = max(0, int(ev.watch_duration_ms))
                dbkt["watch_ms"] += ms
                hbkt["watch_ms"] += ms
                if ev.completion_rate > 0:
                    dbkt["comp_sum"] += float(ev.completion_rate)
                    dbkt["comp_cnt"] += 1
                if cbkt is not None:
                    cbkt["watch_ms"] += ms
                    if ev.completion_rate > 0:
                        cbkt["comp_sum"] += float(ev.completion_rate)
                        cbkt["comp_cnt"] += 1
                        if ev.completion_rate >= 0.25:
                            cbkt["q1"] += 1
                        if ev.completion_rate >= 0.50:
                            cbkt["q2"] += 1
                        if ev.completion_rate >= 0.75:
                            cbkt["q3"] += 1
                        if ev.completion_rate >= 0.90:
                            cbkt["q4"] += 1
            elif ev.event_type == "CONTENT_CLICK" and cbkt is not None:
                cbkt["clicks"] += 1
            elif ev.event_type == "PROFILE_VISIT":
                dbkt["profile_visits"] += 1
                hbkt["profile_visits"] += 1
            elif ev.event_type == "UNFOLLOW":
                dbkt["followers_lost"] += 1

            # Also count watch duration bundled inside CONTENT_VIEW valid events
            if ev.event_type == "CONTENT_VIEW" and ev.is_valid_view and ev.watch_duration_ms > 0:
                ms = max(0, int(ev.watch_duration_ms))
                dbkt["watch_ms"] += ms
                hbkt["watch_ms"] += ms
                if ev.completion_rate > 0:
                    dbkt["comp_sum"] += float(ev.completion_rate)
                    dbkt["comp_cnt"] += 1
                if cbkt is not None:
                    cbkt["watch_ms"] += ms
                    if ev.completion_rate > 0:
                        cbkt["comp_sum"] += float(ev.completion_rate)
                        cbkt["comp_cnt"] += 1
                        if ev.completion_rate >= 0.25:
                            cbkt["q1"] += 1
                        if ev.completion_rate >= 0.50:
                            cbkt["q2"] += 1
                        if ev.completion_rate >= 0.75:
                            cbkt["q3"] += 1
                        if ev.completion_rate >= 0.90:
                            cbkt["q4"] += 1

        # 2. Fold WatchEvents (>= 3000ms & chống double-count với AnalyticsEvent)
        for we in watch_rows:
            if we.watch_duration_ms < 3000:
                continue
            ts = _as_utc(we.watched_at)
            d_val = ts.date()
            dbkt = _d(d_val)
            hbkt = _h(ts)
            cbkt = _cd(we.post_id, d_val)
            viewer_key = str(we.user_id) if we.user_id else (we.session_anon_id or str(we.id))
            v_dedup = (we.post_id, viewer_key)
            if v_dedup not in dbkt["seen_views"]:
                dbkt["seen_views"].add(v_dedup)
                dbkt["views"] += 1
                dbkt["viewers"].add(viewer_key)
                dbkt["watch_ms"] += max(0, int(we.watch_duration_ms))
            if v_dedup not in hbkt["seen_views"]:
                hbkt["seen_views"].add(v_dedup)
                hbkt["views"] += 1
                hbkt["viewers"].add(viewer_key)
                hbkt["watch_ms"] += max(0, int(we.watch_duration_ms))
            if viewer_key not in cbkt["seen_views"]:
                cbkt["seen_views"].add(viewer_key)
                cbkt["views"] += 1
                cbkt["viewers"].add(viewer_key)
                cbkt["watch_ms"] += max(0, int(we.watch_duration_ms))
                if we.completion_rate > 0:
                    cbkt["comp_sum"] += float(we.completion_rate)
                    cbkt["comp_cnt"] += 1
                    if we.completion_rate >= 0.25:
                        cbkt["q1"] += 1
                    if we.completion_rate >= 0.50:
                        cbkt["q2"] += 1
                    if we.completion_rate >= 0.75:
                        cbkt["q3"] += 1
                    if we.completion_rate >= 0.90:
                        cbkt["q4"] += 1

        # 3. Ground-truth engagement tables (Likes, Comments, Shares, Saves, Followers, Ledger)
        for pid, cts in like_rows:
            ts = _as_utc(cts)
            _d(ts.date())["likes"] += 1
            _h(ts)["engagements"] += 1
            _cd(pid, ts.date())["likes"] += 1
        for pid, cts in comment_rows:
            ts = _as_utc(cts)
            _d(ts.date())["comments"] += 1
            _h(ts)["engagements"] += 1
            _cd(pid, ts.date())["comments"] += 1
        for pid, cts in share_rows:
            ts = _as_utc(cts)
            _d(ts.date())["shares"] += 1
            _h(ts)["engagements"] += 1
            _cd(pid, ts.date())["shares"] += 1
        for pid, cts in save_rows:
            ts = _as_utc(cts)
            _d(ts.date())["saves"] += 1
            _h(ts)["engagements"] += 1
            _cd(pid, ts.date())["saves"] += 1
        for fts in follow_rows:
            ts = _as_utc(fts)
            _d(ts.date())["new_followers"] += 1
            _h(ts)["new_followers"] += 1
        for entry in ledger_rows:
            ts = _as_utc(entry.created_at)
            _d(ts.date())["revenue"] += max(0, int(entry.amount))

        # Returning viewers across days inside window
        cumulative_seen_before: set[str] = set()
        today_d = datetime.now(UTC).date()
        _d(today_d)

        total_records = 0
        for s_date in sorted(daily.keys()):
            b = daily[s_date]
            returning = len(b["viewers"] & cumulative_seen_before)
            cumulative_seen_before |= b["viewers"]
            v_cnt = int(b["views"])
            avg_ms = int(b["watch_ms"] // v_cnt) if v_cnt > 0 else 0
            comp_avg = round(b["comp_sum"] / b["comp_cnt"], 4) if b["comp_cnt"] > 0 else 0.0
            net_flw = int(b["new_followers"]) - int(b["followers_lost"])
            rev = int(b["revenue"]) + (v_cnt * 10)

            existing = (
                await self._session.execute(
                    select(CreatorDailyStat).where(
                        CreatorDailyStat.creator_id == creator_id,
                        CreatorDailyStat.stat_date == s_date,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                self._session.add(
                    CreatorDailyStat(
                        creator_id=creator_id,
                        stat_date=s_date,
                        views_count=v_cnt,
                        impressions_count=int(b["impressions"]),
                        unique_viewers=len(b["viewers"]),
                        rewatches_count=int(b["rewatches"]),
                        watch_time_seconds=int(b["watch_ms"] // 1000),
                        avg_watch_duration_ms=avg_ms,
                        completion_rate=comp_avg,
                        likes_count=int(b["likes"]),
                        comments_count=int(b["comments"]),
                        shares_count=int(b["shares"]),
                        saves_count=int(b["saves"]),
                        new_followers=int(b["new_followers"]),
                        followers_lost=int(b["followers_lost"]),
                        net_follower_growth=net_flw,
                        profile_visits=int(b["profile_visits"]),
                        published_count=int(b["published"]),
                        returning_viewers=returning,
                        estimated_revenue_cents=rev,
                    )
                )
            else:
                existing.views_count = v_cnt
                existing.impressions_count = int(b["impressions"])
                existing.unique_viewers = len(b["viewers"])
                existing.rewatches_count = int(b["rewatches"])
                existing.watch_time_seconds = int(b["watch_ms"] // 1000)
                existing.avg_watch_duration_ms = avg_ms
                existing.completion_rate = comp_avg
                existing.likes_count = int(b["likes"])
                existing.comments_count = int(b["comments"])
                existing.shares_count = int(b["shares"])
                existing.saves_count = int(b["saves"])
                existing.new_followers = int(b["new_followers"])
                existing.followers_lost = int(b["followers_lost"])
                existing.net_follower_growth = net_flw
                existing.profile_visits = int(b["profile_visits"])
                existing.published_count = int(b["published"])
                existing.returning_viewers = returning
                existing.estimated_revenue_cents = rev
            total_records += 1

        # Upsert Hourly stats
        for hr, hb in hourly.items():
            existing_hr = (
                await self._session.execute(
                    select(CreatorHourlyStat).where(
                        CreatorHourlyStat.creator_id == creator_id,
                        CreatorHourlyStat.stat_hour == hr,
                    )
                )
            ).scalar_one_or_none()
            if existing_hr is None:
                self._session.add(
                    CreatorHourlyStat(
                        creator_id=creator_id,
                        stat_hour=hr,
                        impressions_count=int(hb["impressions"]),
                        views_count=int(hb["views"]),
                        unique_viewers=len(hb["viewers"]),
                        watch_time_seconds=int(hb["watch_ms"] // 1000),
                        engagements_count=int(hb["engagements"]),
                        profile_visits=int(hb["profile_visits"]),
                        new_followers=int(hb["new_followers"]),
                    )
                )
            else:
                existing_hr.impressions_count = int(hb["impressions"])
                existing_hr.views_count = int(hb["views"])
                existing_hr.unique_viewers = len(hb["viewers"])
                existing_hr.watch_time_seconds = int(hb["watch_ms"] // 1000)
                existing_hr.engagements_count = int(hb["engagements"])
                existing_hr.profile_visits = int(hb["profile_visits"])
                existing_hr.new_followers = int(hb["new_followers"])

        # Upsert Content Daily stats
        for (cid, s_date), cb in content_daily.items():
            v_cnt = int(cb["views"])
            avg_ms = int(cb["watch_ms"] // v_cnt) if v_cnt > 0 else 0
            comp_avg = round(cb["comp_sum"] / cb["comp_cnt"], 4) if cb["comp_cnt"] > 0 else 0.0
            existing_cd = (
                await self._session.execute(
                    select(ContentDailyStat).where(
                        ContentDailyStat.content_id == cid,
                        ContentDailyStat.stat_date == s_date,
                    )
                )
            ).scalar_one_or_none()
            if existing_cd is None:
                self._session.add(
                    ContentDailyStat(
                        content_id=cid,
                        stat_date=s_date,
                        creator_id=creator_id,
                        impressions_count=int(cb["impressions"]),
                        views_count=v_cnt,
                        unique_viewers=len(cb["viewers"]),
                        rewatches_count=int(cb["rewatches"]),
                        watch_time_seconds=int(cb["watch_ms"] // 1000),
                        avg_watch_duration_ms=avg_ms,
                        completion_rate=comp_avg,
                        likes_count=int(cb["likes"]),
                        comments_count=int(cb["comments"]),
                        shares_count=int(cb["shares"]),
                        saves_count=int(cb["saves"]),
                        clicks_count=int(cb["clicks"]),
                        retention_q1_count=int(cb["q1"]),
                        retention_q2_count=int(cb["q2"]),
                        retention_q3_count=int(cb["q3"]),
                        retention_q4_count=int(cb["q4"]),
                    )
                )
            else:
                existing_cd.impressions_count = int(cb["impressions"])
                existing_cd.views_count = v_cnt
                existing_cd.unique_viewers = len(cb["viewers"])
                existing_cd.rewatches_count = int(cb["rewatches"])
                existing_cd.watch_time_seconds = int(cb["watch_ms"] // 1000)
                existing_cd.avg_watch_duration_ms = avg_ms
                existing_cd.completion_rate = comp_avg
                existing_cd.likes_count = int(cb["likes"])
                existing_cd.comments_count = int(cb["comments"])
                existing_cd.shares_count = int(cb["shares"])
                existing_cd.saves_count = int(cb["saves"])
                existing_cd.clicks_count = int(cb["clicks"])
                existing_cd.retention_q1_count = int(cb["q1"])
                existing_cd.retention_q2_count = int(cb["q2"])
                existing_cd.retention_q3_count = int(cb["q3"])
                existing_cd.retention_q4_count = int(cb["q4"])
            total_records += 1

        return total_records

    async def run_platform_rollup(self, *, days: int = 30) -> AnalyticsAggregationJobOut:
        """Tổng hợp chỉ số toàn nền tảng cho Admin Analytics (DAU, WAU, MAU, Volume, Errors)."""
        now = datetime.now(UTC)
        since_dt = (now - timedelta(days=max(1, days) - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        mau_since = (now - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
        job = AnalyticsAggregationJob(
            id=generate_uuid7(),
            job_type="PLATFORM_ROLLUP",
            scope_key=f"platform:{since_dt.date().isoformat()}:{now.date().isoformat()}",
            status="RUNNING",
            attempts=1,
            max_attempts=3,
            started_at=now,
        )
        self._session.add(job)
        await self._session.flush()

        try:
            active_by_day: dict[date, set[uuid.UUID]] = {}
            for row_uid, row_dt in (
                await self._session.execute(
                    select(AnalyticsEvent.user_id, AnalyticsEvent.occurred_at).where(
                        AnalyticsEvent.user_id.is_not(None),
                        AnalyticsEvent.occurred_at >= mau_since,
                    )
                )
            ).all():
                if row_uid is not None:
                    active_by_day.setdefault(_as_utc(row_dt).date(), set()).add(row_uid)
            for row_uid, row_dt in (
                await self._session.execute(
                    select(WatchEvent.user_id, WatchEvent.watched_at).where(
                        WatchEvent.user_id.is_not(None),
                        WatchEvent.watched_at >= mau_since,
                    )
                )
            ).all():
                if row_uid is not None:
                    active_by_day.setdefault(_as_utc(row_dt).date(), set()).add(row_uid)
            for row_uid, row_dt in (
                await self._session.execute(
                    select(AuthSession.user_id, AuthSession.created_at).where(
                        AuthSession.created_at >= mau_since
                    )
                )
            ).all():
                active_by_day.setdefault(_as_utc(row_dt).date(), set()).add(row_uid)

            pub_rows = (
                (
                    await self._session.execute(
                        select(Post.published_at).where(
                            Post.deleted_at.is_(None),
                            Post.status == "PUBLISHED",
                            Post.published_at >= since_dt,
                        )
                    )
                )
                .scalars()
                .all()
            )
            pub_by_day: dict[date, int] = {}
            for dt_val in pub_rows:
                d_val = _as_utc(dt_val).date()
                pub_by_day[d_val] = pub_by_day.get(d_val, 0) + 1

            err_rows = (
                (
                    await self._session.execute(
                        select(AnalyticsIngestionError.created_at).where(
                            AnalyticsIngestionError.created_at >= since_dt
                        )
                    )
                )
                .scalars()
                .all()
            )
            err_by_day: dict[date, int] = {}
            for dt_val in err_rows:
                d_val = _as_utc(dt_val).date()
                err_by_day[d_val] = err_by_day.get(d_val, 0) + 1

            daily_creator_rows = (
                await self._session.execute(
                    select(
                        CreatorDailyStat.stat_date,
                        func.coalesce(func.sum(CreatorDailyStat.views_count), 0),
                        func.coalesce(func.sum(CreatorDailyStat.impressions_count), 0),
                        func.coalesce(
                            func.sum(
                                CreatorDailyStat.likes_count
                                + CreatorDailyStat.comments_count
                                + CreatorDailyStat.shares_count
                                + CreatorDailyStat.saves_count
                            ),
                            0,
                        ),
                    )
                    .where(CreatorDailyStat.stat_date >= since_dt.date())
                    .group_by(CreatorDailyStat.stat_date)
                )
            ).all()
            stats_by_day: dict[date, tuple[int, int, int]] = {
                s_d: (int(v), int(imp), int(eng)) for s_d, v, imp, eng in daily_creator_rows
            }

            processed = 0
            cur_d = since_dt.date()
            end_d = now.date()
            while cur_d <= end_d:
                dau_set = active_by_day.get(cur_d, set())
                wau_set: set[uuid.UUID] = set()
                mau_set: set[uuid.UUID] = set()
                for back in range(30):
                    d_ref = cur_d - timedelta(days=back)
                    u_set = active_by_day.get(d_ref, set())
                    if back < 7:
                        wau_set |= u_set
                    mau_set |= u_set
                v_cnt, imp_cnt, eng_cnt = stats_by_day.get(cur_d, (0, 0, 0))
                existing = (
                    await self._session.execute(
                        select(PlatformDailyStat).where(PlatformDailyStat.stat_date == cur_d)
                    )
                ).scalar_one_or_none()
                if existing is None:
                    self._session.add(
                        PlatformDailyStat(
                            stat_date=cur_d,
                            dau=len(dau_set),
                            wau=len(wau_set),
                            mau=len(mau_set),
                            published_count=pub_by_day.get(cur_d, 0),
                            impressions_count=imp_cnt,
                            views_count=v_cnt,
                            engagements_count=eng_cnt,
                            ingestion_errors_count=err_by_day.get(cur_d, 0),
                        )
                    )
                else:
                    existing.dau = len(dau_set)
                    existing.wau = len(wau_set)
                    existing.mau = len(mau_set)
                    existing.published_count = pub_by_day.get(cur_d, 0)
                    existing.impressions_count = imp_cnt
                    existing.views_count = v_cnt
                    existing.engagements_count = eng_cnt
                    existing.ingestion_errors_count = err_by_day.get(cur_d, 0)
                processed += 1
                cur_d += timedelta(days=1)

            job.status = "COMPLETED"
            job.records_processed = processed
            job.completed_at = datetime.now(UTC)
            await self._session.commit()
            await analytics_cache.invalidate_prefixes("analytics:admin:")
            return self._to_job_out(job)
        except Exception as exc:
            job.status = "FAILED"
            job.error_message = str(exc)[:500]
            job.completed_at = datetime.now(UTC)
            await self._session.commit()
            raise
