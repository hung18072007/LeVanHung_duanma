"""Prompt 06 Media Hardening: variants, processing jobs, visibility & scan_status

Revision ID: 0010_phase6_media_hardening
Revises: 0009_phase5_social_feed_core
Create Date: 2026-12-01 23:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_phase6_media_hardening"
down_revision: str | Sequence[str] | None = "0009_phase5_social_feed_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "media_assets",
        sa.Column("visibility", sa.String(length=20), nullable=False, server_default="PUBLIC"),
    )
    op.add_column(
        "media_assets",
        sa.Column("scan_status", sa.String(length=30), nullable=False, server_default="PENDING"),
    )
    op.add_column("media_assets", sa.Column("aspect_ratio", sa.String(length=20), nullable=True))
    op.add_column(
        "media_assets", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "media_assets", sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True)
    )

    op.create_table(
        "media_variants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("variant_type", sa.String(length=30), nullable=False),
        sa.Column("storage_key", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("bitrate_kbps", sa.Integer(), nullable=True),
        sa.Column("codec", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("media_id", "variant_type", name="uq_media_variant_type"),
        sa.UniqueConstraint("storage_key"),
    )
    op.create_index("idx_media_variants_media", "media_variants", ["media_id"], unique=False)

    op.create_table(
        "media_processing_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("job_type", sa.String(length=40), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="QUEUED"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_media_jobs_media_status", "media_processing_jobs", ["media_id", "status"], unique=False
    )


def downgrade() -> None:
    op.drop_index("idx_media_jobs_media_status", table_name="media_processing_jobs")
    op.drop_table("media_processing_jobs")

    op.drop_index("idx_media_variants_media", table_name="media_variants")
    op.drop_table("media_variants")

    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.drop_column("deleted_at")
        batch_op.drop_column("completed_at")
        batch_op.drop_column("aspect_ratio")
        batch_op.drop_column("scan_status")
        batch_op.drop_column("visibility")
