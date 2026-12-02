import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from core_shared.database import Base, generate_uuid7
from core_shared.models import JSONType


class VideoTemplate(Base):
    __tablename__ = "video_templates"
    __table_args__ = (Index("idx_templates_active_usage", "is_active", "usage_count"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    creator_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    slot_count: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False)
    template_graph_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    preview_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    usage_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class EditorProject(Base):
    __tablename__ = "editor_projects"
    __table_args__ = (Index("idx_editor_user_updated", "user_id", "updated_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    project_type: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="Bản nháp")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    canvas_width: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1080, server_default="1080"
    )
    canvas_height: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1920, server_default="1920"
    )
    fps: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=30, server_default="30")
    aspect_ratio: Mapped[str] = mapped_column(String(20), nullable=False, default="9:16")
    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    timeline_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False)
    template_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("video_templates.id", ondelete="SET NULL"), nullable=True
    )
    render_status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    rendered_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class VideoProjectAsset(Base):
    __tablename__ = "video_project_assets"
    __table_args__ = (
        Index("idx_video_proj_assets_proj", "project_id", "created_at"),
        Index("idx_video_proj_assets_user", "user_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("editor_projects.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    media_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("media_assets.id", ondelete="CASCADE"), nullable=False
    )
    asset_type: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class VideoExport(Base):
    __tablename__ = "video_exports"
    __table_args__ = (
        Index("idx_video_exports_proj_created", "project_id", "created_at"),
        Index("idx_video_exports_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("editor_projects.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(25), nullable=False, default="QUEUED", server_default="QUEUED"
    )
    progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    output_media_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("media_assets.id", ondelete="SET NULL"), nullable=True
    )
    output_format: Mapped[str] = mapped_column(
        String(16), nullable=False, default="mp4", server_default="mp4"
    )
    resolution: Mapped[str] = mapped_column(
        String(16), nullable=False, default="1080p", server_default="1080p"
    )
    fps: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=30, server_default="30")
    quality: Mapped[str] = mapped_column(
        String(20), nullable=False, default="high", server_default="high"
    )
    aspect_ratio: Mapped[str] = mapped_column(
        String(20), nullable=False, default="9:16", server_default="9:16"
    )
    filename: Mapped[str] = mapped_column(
        String(255), nullable=False, default="vyro_export.mp4", server_default="vyro_export.mp4"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
