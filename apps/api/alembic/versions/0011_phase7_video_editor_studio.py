"""Prompt 08 Video Editor Studio: project metadata, project assets & video exports

Revision ID: 0011_phase7_video_editor_studio
Revises: 0010_phase6_media_hardening
Create Date: 2026-12-02 07:50:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_phase7_video_editor_studio"
down_revision: str | Sequence[str] | None = "0010_phase6_media_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("editor_projects", sa.Column("description", sa.Text(), nullable=True))
    op.add_column(
        "editor_projects",
        sa.Column("canvas_width", sa.Integer(), nullable=False, server_default="1080"),
    )
    op.add_column(
        "editor_projects",
        sa.Column("canvas_height", sa.Integer(), nullable=False, server_default="1920"),
    )
    op.add_column(
        "editor_projects",
        sa.Column("fps", sa.SmallInteger(), nullable=False, server_default="30"),
    )
    op.add_column(
        "editor_projects",
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "video_project_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("asset_type", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["editor_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_video_proj_assets_proj",
        "video_project_assets",
        ["project_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_video_proj_assets_user",
        "video_project_assets",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "video_exports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=25), nullable=False, server_default="QUEUED"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("output_media_id", sa.Uuid(), nullable=True),
        sa.Column("output_format", sa.String(length=16), nullable=False, server_default="mp4"),
        sa.Column("resolution", sa.String(length=16), nullable=False, server_default="1080p"),
        sa.Column("fps", sa.SmallInteger(), nullable=False, server_default="30"),
        sa.Column("quality", sa.String(length=20), nullable=False, server_default="high"),
        sa.Column("aspect_ratio", sa.String(length=20), nullable=False, server_default="9:16"),
        sa.Column(
            "filename", sa.String(length=255), nullable=False, server_default="vyro_export.mp4"
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["editor_projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["output_media_id"], ["media_assets.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_video_exports_proj_created",
        "video_exports",
        ["project_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_video_exports_user_status",
        "video_exports",
        ["user_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_video_exports_user_status", table_name="video_exports")
    op.drop_index("idx_video_exports_proj_created", table_name="video_exports")
    op.drop_table("video_exports")

    op.drop_index("idx_video_proj_assets_user", table_name="video_project_assets")
    op.drop_index("idx_video_proj_assets_proj", table_name="video_project_assets")
    op.drop_table("video_project_assets")

    with op.batch_alter_table("editor_projects") as batch_op:
        batch_op.drop_column("duration_ms")
        batch_op.drop_column("fps")
        batch_op.drop_column("canvas_height")
        batch_op.drop_column("canvas_width")
        batch_op.drop_column("description")
