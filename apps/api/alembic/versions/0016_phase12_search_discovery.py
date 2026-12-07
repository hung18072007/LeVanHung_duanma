"""Prompt 13 Global Search, Smart Discovery, Trending & Recommendation Controls

Revision ID: 0016_phase12_search_discovery
Revises: 0015_phase11_trust_safety
Create Date: 2026-12-07 07:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_phase12_search_discovery"
down_revision: str | Sequence[str] | None = "0015_phase11_trust_safety"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _cols(table_name: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()
    existing = _tables()

    if "user_profiles" in existing and "creator_category" not in _cols("user_profiles"):
        with op.batch_alter_table("user_profiles") as batch_op:
            batch_op.add_column(sa.Column("creator_category", sa.String(length=50), nullable=True))

    if "search_documents" not in existing:
        op.create_table(
            "search_documents",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("entity_type", sa.String(length=20), nullable=False),
            sa.Column("entity_id", sa.Uuid(), nullable=False),
            sa.Column(
                "owner_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=True,
            ),
            sa.Column("raw_text", sa.Text(), nullable=False, server_default=""),
            sa.Column("normalized_text", sa.Text(), nullable=False, server_default=""),
            sa.Column("tokens_json", json_type, nullable=False, server_default="[]"),
            sa.Column("popularity_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("is_public", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "moderation_status", sa.String(length=25), nullable=False, server_default="APPROVED"
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.UniqueConstraint("entity_type", "entity_id", name="uq_search_doc_entity"),
        )
        op.create_index(
            "idx_search_docs_scope",
            "search_documents",
            ["entity_type", "is_public", "moderation_status"],
        )
        op.create_index("idx_search_docs_owner", "search_documents", ["owner_id"])
        if is_pg:
            op.execute(
                "CREATE INDEX IF NOT EXISTS idx_search_docs_fts "
                "ON search_documents USING GIN (to_tsvector('simple', raw_text))"
            )

    if "search_history" not in existing:
        op.create_table(
            "search_history",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("query_text", sa.String(length=120), nullable=False),
            sa.Column("normalized_query", sa.String(length=120), nullable=False),
            sa.Column("search_type", sa.String(length=20), nullable=False, server_default="all"),
            sa.Column("result_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_search_history_user_time", "search_history", ["user_id", "created_at"]
        )

    if "search_queries" not in existing:
        op.create_table(
            "search_queries",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("normalized_query", sa.String(length=120), unique=True, nullable=False),
            sa.Column("display_query", sa.String(length=120), nullable=False),
            sa.Column("total_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("zero_result_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("click_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("autocomplete_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("avg_latency_ms", sa.Float(), nullable=False, server_default="0"),
            sa.Column(
                "last_searched_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
        op.create_index(
            "idx_search_queries_count", "search_queries", ["total_count", "last_searched_at"]
        )

    if "search_click_events" not in existing:
        op.create_table(
            "search_click_events",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("normalized_query", sa.String(length=120), nullable=False),
            sa.Column("target_type", sa.String(length=20), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
            sa.Column(
                "from_autocomplete", sa.Boolean(), nullable=False, server_default=sa.false()
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_search_click_query_time", "search_click_events", ["normalized_query", "created_at"]
        )

    if "user_interests" not in existing:
        op.create_table(
            "user_interests",
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("preferred_topics_json", json_type, nullable=False, server_default="[]"),
            sa.Column("hidden_topics_json", json_type, nullable=False, server_default="[]"),
            sa.Column("hidden_post_ids_json", json_type, nullable=False, server_default="[]"),
            sa.Column("hidden_creator_ids_json", json_type, nullable=False, server_default="[]"),
            sa.Column(
                "language_preference", sa.String(length=15), nullable=False, server_default="vi"
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )

    if "user_followed_hashtags" not in existing:
        op.create_table(
            "user_followed_hashtags",
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "hashtag_id",
                sa.Uuid(),
                sa.ForeignKey("hashtags.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index("idx_followed_hashtags_tag", "user_followed_hashtags", ["hashtag_id"])

    if "recommendation_impressions" not in existing:
        op.create_table(
            "recommendation_impressions",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "post_id",
                sa.Uuid(),
                sa.ForeignKey("posts.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("source", sa.String(length=30), nullable=False, server_default="EXPLORE"),
            sa.Column("score", sa.Float(), nullable=False, server_default="0"),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_rec_impressions_user_time", "recommendation_impressions", ["user_id", "created_at"]
        )

    if "recommendation_feedback" not in existing:
        op.create_table(
            "recommendation_feedback",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "post_id",
                sa.Uuid(),
                sa.ForeignKey("posts.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("feedback_type", sa.String(length=30), nullable=False),
            sa.Column("topic", sa.String(length=100), nullable=True),
            sa.Column("reason", sa.String(length=250), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_rec_feedback_user_post", "recommendation_feedback", ["user_id", "post_id"]
        )

    if "trending_snapshots" not in existing:
        op.create_table(
            "trending_snapshots",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("window", sa.String(length=10), nullable=False, server_default="24h"),
            sa.Column("entity_type", sa.String(length=20), nullable=False),
            sa.Column("entity_id", sa.String(length=100), nullable=False),
            sa.Column("title", sa.String(length=140), nullable=False),
            sa.Column("score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("metrics_json", json_type, nullable=False, server_default="{}"),
            sa.Column(
                "computed_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
        op.create_index(
            "idx_trending_window_type",
            "trending_snapshots",
            ["window", "entity_type", "computed_at"],
        )


def downgrade() -> None:
    existing = _tables()
    for tbl in (
        "trending_snapshots",
        "recommendation_feedback",
        "recommendation_impressions",
        "user_followed_hashtags",
        "user_interests",
        "search_click_events",
        "search_queries",
        "search_history",
        "search_documents",
    ):
        if tbl in existing:
            op.drop_table(tbl)

    if "user_profiles" in existing and "creator_category" in _cols("user_profiles"):
        with op.batch_alter_table("user_profiles") as batch_op:
            batch_op.drop_column("creator_category")
