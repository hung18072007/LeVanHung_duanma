"""Phase 2 Creative Studio tables: video_templates and editor_projects

Revision ID: 0003_phase2_creative_studio
Revises: 0002_phase1_mvp_social
Create Date: 2026-12-01 09:20:00
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from core_shared.database import generate_uuid7

revision: str = "0003_phase2_creative_studio"
down_revision: str | Sequence[str] | None = "0002_phase1_mvp_social"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()

    op.create_table(
        "video_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("slot_count", sa.SmallInteger(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("template_graph_json", json_type, nullable=False),
        sa.Column("preview_media_id", sa.Uuid(), nullable=True),
        sa.Column("usage_count", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["creator_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["preview_media_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_templates_active_usage", "video_templates", ["is_active", "usage_count"], unique=False
    )

    op.create_table(
        "editor_projects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("project_type", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("aspect_ratio", sa.String(length=10), nullable=False),
        sa.Column("timeline_json", json_type, nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=True),
        sa.Column("render_status", sa.String(length=20), nullable=False),
        sa.Column("rendered_media_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["rendered_media_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["template_id"], ["video_templates.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_editor_user_updated", "editor_projects", ["user_id", "updated_at"], unique=False
    )

    templates_table = sa.table(
        "video_templates",
        sa.column("id", sa.Uuid()),
        sa.column("creator_id", sa.Uuid()),
        sa.column("title", sa.String()),
        sa.column("category", sa.String()),
        sa.column("slot_count", sa.SmallInteger()),
        sa.column("duration_ms", sa.Integer()),
        sa.column("template_graph_json", json_type),
        sa.column("preview_media_id", sa.Uuid()),
        sa.column("usage_count", sa.Integer()),
        sa.column("is_active", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        templates_table,
        [
            {
                "id": generate_uuid7(),
                "creator_id": None,
                "title": "Beat Sync 3-Clip",
                "category": "beat_sync",
                "slot_count": 3,
                "duration_ms": 9000,
                "template_graph_json": {
                    "aspect_ratio": "9:16",
                    "filter_preset": "obsidian",
                    "slots": [
                        {"index": 0, "duration_ms": 3000, "transition": "fade"},
                        {"index": 1, "duration_ms": 3000, "transition": "zoom"},
                        {"index": 2, "duration_ms": 3000, "transition": "slide"},
                    ],
                },
                "preview_media_id": None,
                "usage_count": 0,
                "is_active": True,
                "created_at": now,
            },
            {
                "id": generate_uuid7(),
                "creator_id": None,
                "title": "Travel Quick Cut",
                "category": "travel",
                "slot_count": 4,
                "duration_ms": 12000,
                "template_graph_json": {
                    "aspect_ratio": "9:16",
                    "filter_preset": "warm_film",
                    "slots": [
                        {"index": 0, "duration_ms": 3000, "transition": "fade"},
                        {"index": 1, "duration_ms": 3000, "transition": "fade"},
                        {"index": 2, "duration_ms": 3000, "transition": "slide"},
                        {"index": 3, "duration_ms": 3000, "transition": "fade"},
                    ],
                },
                "preview_media_id": None,
                "usage_count": 0,
                "is_active": True,
                "created_at": now,
            },
            {
                "id": generate_uuid7(),
                "creator_id": None,
                "title": "Product Showcase 6s",
                "category": "product",
                "slot_count": 2,
                "duration_ms": 6000,
                "template_graph_json": {
                    "aspect_ratio": "9:16",
                    "filter_preset": "cyber",
                    "slots": [
                        {"index": 0, "duration_ms": 3000, "transition": "zoom"},
                        {"index": 1, "duration_ms": 3000, "transition": "fade"},
                    ],
                },
                "preview_media_id": None,
                "usage_count": 0,
                "is_active": True,
                "created_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("idx_editor_user_updated", table_name="editor_projects")
    op.drop_table("editor_projects")
    op.drop_index("idx_templates_active_usage", table_name="video_templates")
    op.drop_table("video_templates")
