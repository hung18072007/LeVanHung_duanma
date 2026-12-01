"""Prompt 05 Social Feed Core: post_shares table, posts.status, comments.updated_at

Revision ID: 0009_phase5_social_feed_core
Revises: 0008_phase4_auth_hardening
Create Date: 2026-12-01 22:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_phase5_social_feed_core"
down_revision: str | Sequence[str] | None = "0008_phase4_auth_hardening"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "posts",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PUBLISHED"),
    )
    op.create_index("idx_posts_status_visibility", "posts", ["status", "visibility"], unique=False)
    op.add_column("comments", sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "post_shares",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("share_type", sa.String(length=20), nullable=False, server_default="LINK"),
        sa.Column("message", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_post_shares_post_user", "post_shares", ["post_id", "user_id"], unique=False
    )
    op.create_index(
        "idx_post_shares_post_time", "post_shares", ["post_id", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("idx_post_shares_post_time", table_name="post_shares")
    op.drop_index("idx_post_shares_post_user", table_name="post_shares")
    op.drop_table("post_shares")

    with op.batch_alter_table("comments") as batch_op:
        batch_op.drop_column("updated_at")

    op.drop_index("idx_posts_status_visibility", table_name="posts")
    with op.batch_alter_table("posts") as batch_op:
        batch_op.drop_column("status")
