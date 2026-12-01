"""Prompt 04 Auth & Session Security Hardening Columns

Revision ID: 0008_phase4_auth_hardening
Revises: 0007_phase6_recs_and_commerce
Create Date: 2026-12-01 17:25:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008_phase4_auth_hardening"
down_revision: str | Sequence[str] | None = "0007_phase6_recs_and_commerce"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("full_name", sa.String(length=100), nullable=True))
    op.add_column(
        "users",
        sa.Column("failed_login_attempts", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("users", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "users", sa.Column("accepted_terms_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("auth_sessions", sa.Column("user_agent", sa.String(length=512), nullable=True))
    op.add_column(
        "auth_sessions", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    with op.batch_alter_table("auth_sessions") as batch_op:
        batch_op.drop_column("last_used_at")
        batch_op.drop_column("user_agent")

    with op.batch_alter_table("users") as batch_op:
        batch_op.drop_column("accepted_terms_at")
        batch_op.drop_column("locked_until")
        batch_op.drop_column("failed_login_attempts")
        batch_op.drop_column("full_name")
