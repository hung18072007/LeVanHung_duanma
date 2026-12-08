import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from core_shared.database import Base, generate_uuid7
from core_shared.models import JSONType


class AnalyticsEvent(Base):
    """Bảng sự kiện thô chuẩn hóa cho Feed, Video, Profile, Follow & Creator Analytics."""

    __tablename__ = "analytics_events"
    __table_args__ = (
        Index("idx_an_events_creator_time", "creator_id", "occurred_at"),
        Index("idx_an_events_content_time", "content_id", "occurred_at"),
        Index("idx_an_events_type_time", "event_type", "occurred_at"),
        Index("idx_an_events_user_time", "user_id", "occurred_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    content_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="SET NULL"), nullable=True
    )
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, default="anon")
    surface: Mapped[str] = mapped_column(String(30), nullable=False, default="FEED")
    dedup_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    watch_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    video_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    completion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_valid_view: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class AnalyticsIngestionError(Base):
    """Nhật ký lỗi thu thập/validate event cho Admin Analytics (không lưu PII nhạy cảm)."""

    __tablename__ = "analytics_ingestion_errors"
    __table_args__ = (Index("idx_an_ingest_err_time", "created_at", "error_code"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, default="UNKNOWN")
    error_code: Mapped[str] = mapped_column(String(50), nullable=False)
    reason: Mapped[str] = mapped_column(String(255), nullable=False)
    surface: Mapped[str] = mapped_column(String(30), nullable=False, default="UNKNOWN")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class CreatorHourlyStat(Base):
    """Bảng tổng hợp theo giờ UTC phục vụ khung giờ hoạt động & biểu đồ chi tiết."""

    __tablename__ = "creator_hourly_stats"

    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    stat_hour: Mapped[datetime] = mapped_column(DateTime(timezone=True), primary_key=True)
    impressions_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    views_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    unique_viewers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watch_time_seconds: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    engagements_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    profile_visits: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    new_followers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class ContentDailyStat(Base):
    """Tổng hợp theo từng bài đăng/video và từng ngày UTC (tránh N+1 & full-scan)."""

    __tablename__ = "content_daily_stats"
    __table_args__ = (Index("idx_content_daily_creator_date", "creator_id", "stat_date"),)

    content_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    stat_date: Mapped[date] = mapped_column(Date, primary_key=True)
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    impressions_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    views_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    unique_viewers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    rewatches_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    watch_time_seconds: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    avg_watch_duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_rate: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    likes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    comments_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shares_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saves_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    clicks_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retention_q1_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retention_q2_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retention_q3_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    retention_q4_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class PlatformDailyStat(Base):
    """Chỉ số nền tảng theo ngày cho Admin Analytics (DAU, WAU, MAU, Volume, Errors)."""

    __tablename__ = "platform_daily_stats"

    stat_date: Mapped[date] = mapped_column(Date, primary_key=True)
    dau: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wau: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    mau: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    published_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    impressions_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    views_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    engagements_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    ingestion_errors_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class AnalyticsAggregationJob(Base):
    """Theo dõi job tổng hợp idempotent, retry/backoff & dead-letter lỗi."""

    __tablename__ = "analytics_aggregation_jobs"
    __table_args__ = (Index("idx_an_jobs_type_status", "job_type", "status", "started_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    job_type: Mapped[str] = mapped_column(String(40), nullable=False)
    scope_key: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(25), nullable=False, default="RUNNING")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    records_processed: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AnalyticsExportJob(Base):
    """Yêu cầu xuất CSV Analytics có chữ ký bảo vệ, giới hạn kích thước & hết hạn."""

    __tablename__ = "analytics_export_jobs"
    __table_args__ = (Index("idx_an_exports_creator_time", "creator_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(25), nullable=False, default="PROCESSING")
    range_key: Mapped[str] = mapped_column(String(20), nullable=False, default="28d")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    file_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
