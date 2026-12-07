import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from core_shared.database import Base, generate_uuid7
from core_shared.models import JSONType


class SearchDocument(Base):
    """Chỉ mục tìm kiếm chuẩn hóa cho User, Post, Video, Image, Comment, Hashtag."""

    __tablename__ = "search_documents"
    __table_args__ = (
        UniqueConstraint("entity_type", "entity_id", name="uq_search_doc_entity"),
        Index("idx_search_docs_scope", "entity_type", "is_public", "moderation_status"),
        Index("idx_search_docs_owner", "owner_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    owner_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=True
    )
    raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    normalized_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tokens_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    popularity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_public: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    moderation_status: Mapped[str] = mapped_column(String(25), nullable=False, default="APPROVED")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class SearchHistory(Base):
    """Lịch sử tìm kiếm riêng tư của từng tài khoản đăng nhập."""

    __tablename__ = "search_history"
    __table_args__ = (Index("idx_search_history_user_time", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    query_text: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_query: Mapped[str] = mapped_column(String(120), nullable=False)
    search_type: Mapped[str] = mapped_column(String(20), nullable=False, default="all")
    result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class SearchQueryStat(Base):
    """Thống kê tổng hợp ẩn danh cho Popular Searches & Admin Analytics."""

    __tablename__ = "search_queries"
    __table_args__ = (Index("idx_search_queries_count", "total_count", "last_searched_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    normalized_query: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    display_query: Mapped[str] = mapped_column(String(120), nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    zero_result_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    click_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    autocomplete_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    avg_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    last_searched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class SearchClickEvent(Base):
    """Ghi nhận lượt click kết quả tìm kiếm phục vụ đánh giá chất lượng ranking."""

    __tablename__ = "search_click_events"
    __table_args__ = (Index("idx_search_click_query_time", "normalized_query", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    normalized_query: Mapped[str] = mapped_column(String(120), nullable=False)
    target_type: Mapped[str] = mapped_column(String(20), nullable=False)
    target_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    from_autocomplete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class UserInterestSetting(Base):
    """Tùy chọn chủ đề quan tâm / ẩn nội dung cho Recommendation Controls."""

    __tablename__ = "user_interests"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    preferred_topics_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    hidden_topics_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    hidden_post_ids_json: Mapped[list[str]] = mapped_column(JSONType, nullable=False, default=list)
    hidden_creator_ids_json: Mapped[list[str]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    language_preference: Mapped[str] = mapped_column(String(15), nullable=False, default="vi")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class UserFollowedHashtag(Base):
    """Danh sách hashtag mà người dùng đang theo dõi."""

    __tablename__ = "user_followed_hashtags"
    __table_args__ = (Index("idx_followed_hashtags_tag", "hashtag_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    hashtag_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("hashtags.id", ondelete="CASCADE"), primary_key=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class RecommendationImpression(Base):
    """Lưu lượt hiển thị bài viết đề xuất để giảm lặp lại nội dung."""

    __tablename__ = "recommendation_impressions"
    __table_args__ = (Index("idx_rec_impressions_user_time", "user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="EXPLORE")
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class RecommendationFeedback(Base):
    """Phản hồi trực tiếp của người dùng (NOT_INTERESTED / HIDE / HIDE_TOPIC)."""

    __tablename__ = "recommendation_feedback"
    __table_args__ = (Index("idx_rec_feedback_user_post", "user_id", "post_id"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), nullable=False
    )
    feedback_type: Mapped[str] = mapped_column(String(30), nullable=False)
    topic: Mapped[str | None] = mapped_column(String(100), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(250), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class TrendingSnapshot(Base):
    """Snapshot xu hướng tính theo cửa sổ thời gian (1h, 6h, 24h, 7d) từ dữ liệu thật."""

    __tablename__ = "trending_snapshots"
    __table_args__ = (Index("idx_trending_window_type", "window", "entity_type", "computed_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    window: Mapped[str] = mapped_column(String(10), nullable=False, default="24h")
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[str] = mapped_column(String(100), nullable=False)
    title: Mapped[str] = mapped_column(String(140), nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
