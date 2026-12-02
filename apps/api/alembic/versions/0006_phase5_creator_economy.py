"""Phase 5 Creator Economy & Commerce Hooks

Revision ID: 0006_phase5_creator_economy
Revises: 0005_phase4_ai_studio
Create Date: 2026-12-01 13:42:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_phase5_creator_economy"
down_revision: str | Sequence[str] | None = "0005_phase4_ai_studio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "creator_daily_stats",
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("stat_date", sa.Date(), nullable=False),
        sa.Column("views_count", sa.BigInteger(), nullable=False),
        sa.Column("watch_time_seconds", sa.BigInteger(), nullable=False),
        sa.Column("likes_count", sa.Integer(), nullable=False),
        sa.Column("comments_count", sa.Integer(), nullable=False),
        sa.Column("shares_count", sa.Integer(), nullable=False),
        sa.Column("new_followers", sa.Integer(), nullable=False),
        sa.Column("estimated_revenue_cents", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["creator_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("creator_id", "stat_date"),
    )

    op.create_table(
        "creator_wallets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("available_balance", sa.BigInteger(), nullable=False),
        sa.Column("pending_balance", sa.BigInteger(), nullable=False),
        sa.Column("monetization_tier", sa.String(length=30), nullable=False),
        sa.Column("monetization_enabled", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "wallet_ledger_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("wallet_user_id", sa.Uuid(), nullable=False),
        sa.Column("entry_type", sa.String(length=30), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("balance_after", sa.BigInteger(), nullable=False),
        sa.Column("reference_id", sa.Uuid(), nullable=True),
        sa.Column("counterparty_user_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["wallet_user_id"], ["creator_wallets.user_id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "idx_wallet_ledger_user_time",
        "wallet_ledger_entries",
        ["wallet_user_id", "created_at"],
        unique=False,
    )

    op.create_table(
        "creator_subscriptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("subscriber_id", sa.Uuid(), nullable=False),
        sa.Column("creator_id", sa.Uuid(), nullable=False),
        sa.Column("tier_name", sa.String(length=60), nullable=False),
        sa.Column("price_amount", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["creator_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subscriber_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_creator_subs_creator",
        "creator_subscriptions",
        ["creator_id", "status"],
        unique=False,
    )
    op.create_index(
        "idx_creator_subs_subscriber",
        "creator_subscriptions",
        ["subscriber_id", "status"],
        unique=False,
    )

    op.create_table(
        "payout_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("destination_info", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("reviewed_by", sa.Uuid(), nullable=True),
        sa.Column("review_note", sa.String(length=300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["creator_wallets.user_id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_payouts_status_time", "payout_requests", ["status", "created_at"], unique=False
    )

    op.create_table(
        "commerce_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("seller_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("price_amount", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("thumbnail_url", sa.Text(), nullable=True),
        sa.Column("external_or_shop_url", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_commerce_seller_status", "commerce_products", ["seller_id", "status"], unique=False
    )

    op.create_table(
        "post_product_tags",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("timestamp_ms", sa.Integer(), nullable=True),
        sa.Column("pos_x", sa.Float(), nullable=True),
        sa.Column("pos_y", sa.Float(), nullable=True),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["product_id"], ["commerce_products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id", "product_id"),
    )


def downgrade() -> None:
    op.drop_table("post_product_tags")
    op.drop_index("idx_commerce_seller_status", table_name="commerce_products")
    op.drop_table("commerce_products")
    op.drop_index("idx_payouts_status_time", table_name="payout_requests")
    op.drop_table("payout_requests")
    op.drop_index("idx_creator_subs_subscriber", table_name="creator_subscriptions")
    op.drop_index("idx_creator_subs_creator", table_name="creator_subscriptions")
    op.drop_table("creator_subscriptions")
    op.drop_index("idx_wallet_ledger_user_time", table_name="wallet_ledger_entries")
    op.drop_table("wallet_ledger_entries")
    op.drop_table("creator_wallets")
    op.drop_table("creator_daily_stats")
