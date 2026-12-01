import uuid
from datetime import UTC, datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from core_shared.database import Base
from core_shared.models import JSONType


class PostEmbedding(Base):
    """Lưu vector biểu diễn nội dung bài đăng cho Two-Tower Retrieval."""

    __tablename__ = "post_embeddings"

    post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    vector_json: Mapped[list[float]] = mapped_column(JSONType, nullable=False, default=list)
    token_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class UserInterestProfile(Base):
    """Hồ sơ sở thích vector của người dùng tổng hợp từ WatchEvent, Like, Bookmark."""

    __tablename__ = "user_interest_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    vector_json: Mapped[list[float]] = mapped_column(JSONType, nullable=False, default=list)
    preferred_types_json: Mapped[dict[str, float]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    signal_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )
