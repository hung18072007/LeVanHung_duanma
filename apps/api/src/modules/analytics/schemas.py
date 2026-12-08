import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

AnalyticsEventType = Literal[
    "CONTENT_IMPRESSION",
    "CONTENT_VIEW",
    "VIDEO_PLAY",
    "VIDEO_WATCH_DURATION",
    "VIDEO_COMPLETION",
    "VIDEO_REWATCH",
    "LIKE",
    "UNLIKE",
    "COMMENT",
    "SHARE",
    "SAVE",
    "UNSAVE",
    "PROFILE_VISIT",
    "FOLLOW",
    "UNFOLLOW",
    "CONTENT_CLICK",
    "CONTENT_PUBLISHED",
    "CONTENT_DELETED",
]

AnalyticsSurface = Literal[
    "FEED",
    "EXPLORE",
    "SEARCH",
    "PROFILE",
    "HASHTAG",
    "CREATOR_HUB",
    "MESSAGING",
    "DIRECT",
    "STUDIO",
]

AnalyticsRangeKey = Literal["7d", "28d", "30d", "90d", "12m", "custom"]
AnalyticsGranularity = Literal["hourly", "daily", "weekly", "monthly"]
ContentSortKey = Literal["views", "engagement", "watch_time", "growth", "underperforming"]


class AnalyticsEventItemIn(BaseModel):
    event_type: AnalyticsEventType
    content_id: uuid.UUID | None = None
    creator_id: uuid.UUID | None = None
    session_id: str | None = Field(default=None, min_length=3, max_length=64)
    surface: AnalyticsSurface = "FEED"
    watch_duration_ms: int = Field(default=0, ge=0, le=14_400_000)
    video_duration_ms: int | None = Field(default=None, ge=1, le=14_400_000)
    completion_rate: float | None = Field(default=None, ge=0.0, le=2.0)
    dedup_key: str | None = Field(default=None, min_length=4, max_length=128)
    occurred_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class IngestAnalyticsEventsRequest(BaseModel):
    session_id: str | None = Field(default=None, min_length=3, max_length=64)
    events: list[AnalyticsEventItemIn] = Field(min_length=1, max_length=50)


class IngestAnalyticsEventsOut(BaseModel):
    accepted: int
    deduplicated: int
    rejected: int
    valid_views_counted: int
    rejected_reasons: list[str] = Field(default_factory=list)


class AnalyticsDailyPointOut(BaseModel):
    stat_date: date
    views_count: int
    impressions_count: int = 0
    unique_viewers: int = 0
    watch_time_seconds: int
    avg_watch_duration_ms: int = 0
    completion_rate: float = 0.0
    likes_count: int
    comments_count: int
    shares_count: int
    saves_count: int = 0
    new_followers: int
    followers_lost: int = 0
    net_follower_growth: int = 0
    profile_visits: int = 0
    published_count: int = 0
    estimated_revenue_cents: int = 0


class TopContentSummaryOut(BaseModel):
    id: uuid.UUID
    caption: str
    post_type: str
    is_sponsored: bool
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    impressions_count: int = 0
    views_count: int
    unique_viewers: int = 0
    likes_count: int
    comments_count: int
    shares_count: int
    saves_count: int = 0
    engagement_rate: float = 0.0
    avg_watch_duration_sec: float = 0.0


class CreatorAnalyticsSummaryV2Out(BaseModel):
    views: int
    impressions: int = 0
    unique_viewers: int = 0
    total_engagement: int = 0
    watch_hours: float
    total_watch_time_sec: int = 0
    avg_watch_duration_sec: float = 0.0
    completion_rate: float = 0.0
    rewatch_rate: float = 0.0
    engagement_rate: float
    new_followers: int
    followers_gained: int = 0
    followers_lost: int = 0
    net_follower_growth: int = 0
    published_content_count: int = 0
    profile_visits: int = 0
    likes: int
    comments: int
    shares: int
    saves: int = 0
    returning_viewers: int = 0
    estimated_revenue_vnd: int = 0


class CreatorOverviewResponseOut(BaseModel):
    range: AnalyticsRangeKey
    start_date: date
    end_date: date
    timezone_offset_minutes: int = 0
    summary: CreatorAnalyticsSummaryV2Out
    daily_series: list[AnalyticsDailyPointOut]
    top_posts: list[TopContentSummaryOut]


class AnalyticsTimeSeriesPointOut(BaseModel):
    bucket_key: str
    label: str
    impressions: int
    views: int
    unique_viewers: int
    watch_time_seconds: int
    likes: int
    comments: int
    shares: int
    saves: int
    engagements: int
    engagement_rate: float
    followers_gained: int
    followers_lost: int
    net_follower_growth: int
    profile_visits: int


class CreatorTimeSeriesOut(BaseModel):
    granularity: AnalyticsGranularity
    range_key: AnalyticsRangeKey
    start_date: date
    end_date: date
    timezone_offset_minutes: int = 0
    points: list[AnalyticsTimeSeriesPointOut]


class CreatorContentItemOut(BaseModel):
    id: uuid.UUID
    post_type: str
    caption: str
    thumbnail_url: str | None = None
    published_at: datetime
    is_sponsored: bool = False
    impressions: int
    views: int
    unique_viewers: int
    rewatches: int
    rewatch_rate: float
    watch_time_seconds: int
    avg_watch_duration_sec: float
    completion_rate: float
    likes: int
    comments: int
    shares: int
    saves: int
    clicks: int
    total_engagement: int
    engagement_rate: float
    growth_views: int = 0


class CreatorContentListOut(BaseModel):
    items: list[CreatorContentItemOut]
    total_count: int
    has_more: bool
    next_cursor: str | None = None
    sort: ContentSortKey
    post_type: str | None = None


class RetentionMilestoneOut(BaseModel):
    label: str
    viewers_count: int
    retention_pct: float


class SurfaceBreakdownOut(BaseModel):
    surface: str
    views: int
    impressions: int


class CreatorContentDetailOut(BaseModel):
    content: CreatorContentItemOut
    daily_series: list[AnalyticsTimeSeriesPointOut]
    retention_milestones: list[RetentionMilestoneOut]
    surface_breakdown: list[SurfaceBreakdownOut]
    data_availability_note: str | None = None


class HourlyActivityOut(BaseModel):
    hour_utc: int
    label: str
    views: int
    engagements: int
    profile_visits: int


class CreatorAudienceInsightsOut(BaseModel):
    range_key: AnalyticsRangeKey
    start_date: date
    end_date: date
    followers_gained: int
    followers_lost: int
    net_follower_growth: int
    total_followers: int
    returning_viewers: int
    new_viewers: int
    hourly_activity: list[HourlyActivityOut]
    follower_growth_series: list[AnalyticsTimeSeriesPointOut]
    top_performing_content: list[CreatorContentItemOut]
    privacy_notice: str


class CreateAnalyticsExportRequest(BaseModel):
    range_key: AnalyticsRangeKey = "28d"
    start_date: date | None = None
    end_date: date | None = None
    post_type: Literal["VIDEO", "IMAGE", "TEXT", "MIXED"] | None = None


class AnalyticsExportOut(BaseModel):
    id: uuid.UUID
    status: str
    range_key: str
    start_date: date
    end_date: date
    row_count: int
    file_size_bytes: int | None = None
    download_url: str | None = None
    expires_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class PlatformDailyStatOut(BaseModel):
    stat_date: date
    dau: int
    wau: int
    mau: int
    published_count: int
    impressions_count: int
    views_count: int
    engagements_count: int
    ingestion_errors_count: int


class AnalyticsIngestionErrorOut(BaseModel):
    id: uuid.UUID
    event_type: str
    error_code: str
    reason: str
    surface: str
    created_at: datetime


class AnalyticsAggregationJobOut(BaseModel):
    id: uuid.UUID
    job_type: str
    scope_key: str
    status: str
    attempts: int
    max_attempts: int
    records_processed: int
    error_message: str | None = None
    started_at: datetime
    completed_at: datetime | None = None
    next_retry_at: datetime | None = None


class AdminPlatformAnalyticsOut(BaseModel):
    dau: int
    wau: int
    mau: int
    published_volume: int
    views_volume: int
    impressions_volume: int
    engagement_volume: int
    ingestion_errors_count: int
    failed_jobs_count: int
    daily_series: list[PlatformDailyStatOut]
    recent_errors: list[AnalyticsIngestionErrorOut]
    recent_jobs: list[AnalyticsAggregationJobOut]
