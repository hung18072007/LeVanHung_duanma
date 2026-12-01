"""Phase 6 Two-Tower Recommendations & Social Commerce Orders

Revision ID: 0007_phase6_recs_and_commerce
Revises: 0006_phase5_creator_economy
Create Date: 2026-12-01 13:56:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0007_phase6_recs_and_commerce"
down_revision: str | Sequence[str] | None = "0006_phase5_creator_economy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()

    op.create_table(
        "post_embeddings",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("vector_json", json_type, nullable=False),
        sa.Column("token_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id"),
    )

    op.create_table(
        "user_interest_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("vector_json", json_type, nullable=False),
        sa.Column("preferred_types_json", json_type, nullable=False),
        sa.Column("signal_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "commerce_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("buyer_id", sa.Uuid(), nullable=False),
        sa.Column("seller_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=True),
        sa.Column("affiliate_creator_id", sa.Uuid(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.BigInteger(), nullable=False),
        sa.Column("total_amount", sa.BigInteger(), nullable=False),
        sa.Column("affiliate_commission", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("shipping_address", sa.String(length=300), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["commerce_products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index(
        "idx_commerce_orders_buyer",
        "commerce_orders",
        ["buyer_id", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_commerce_orders_seller",
        "commerce_orders",
        ["seller_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("idx_commerce_orders_seller", table_name="commerce_orders")
    op.drop_index("idx_commerce_orders_buyer", table_name="commerce_orders")
    op.drop_table("commerce_orders")
    op.drop_table("user_interest_profiles")
    op.drop_table("post_embeddings")
