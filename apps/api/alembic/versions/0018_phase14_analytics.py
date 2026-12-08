"""Prompt 15 Analytics Events, Aggregation Rollups, Export & Admin Stats

Revision ID: 0018_phase14_analytics
Revises: 0017_phase13_privacy_security
Create Date: 2026-12-08 07:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018_phase14_analytics"
down_revision: str | Sequence[str] | None = "0017_phase13_privacy_security"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _cols(table_name: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table_name)}


def _json_type(is_pg: bool):
    return postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    existing_tables = _tables()

    if "creator_daily_stats" in existing_tables:
        cols = _cols("creator_daily_stats")
        with op.batch_alter_table("creator_daily_stats") as batch_op:
            for col_name, col_type, default_val in (
                ("impressions_count", sa.BigInteger(), "0"),
                ("unique_viewers", sa.Integer(), "0"),
                ("rewatches_count", sa.Integer(), "0"),
                ("avg_watch_duration_ms", sa.Integer(), "0"),
                ("completion_rate", sa.Float(), "0"),
                ("saves_count", sa.Integer(), "0"),
                ("followers_lost", sa.Integer(), "0"),
                ("net_follower_growth", sa.Integer(), "0"),
                ("profile_visits", sa.Integer(), "0"),
                ("published_count", sa.Integer(), "0"),
                ("returning_viewers", sa.Integer(), "0"),
            ):
                if col_name not in cols:
                    batch_op.add_column(
                        sa.Column(col_name, col_type, nullable=False, server_default=default_val)
                    )

    if "analytics_events" not in existing_tables:
        op.create_table(
            "analytics_events",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("event_type", sa.String(40), nullable=False),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "content_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("posts.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "creator_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("session_id", sa.String(64), nullable=False, server_default="anon"),
            sa.Column("surface", sa.String(30), nullable=False, server_default="FEED"),
            sa.Column("dedup_key", sa.String(128), unique=True, nullable=True),
            sa.Column("watch_duration_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("video_duration_ms", sa.Integer(), nullable=True),
            sa.Column("completion_rate", sa.Float(), nullable=False, server_default="0"),
            sa.Column(
                "is_valid_view", sa.Boolean(), nullable=False, server_default=sa.text("false")
            ),
            sa.Column(
                "metadata_json", _json_type(is_pg), nullable=False, server_default=sa.text("'{}'")
            ),
            sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "idx_an_events_creator_time", "analytics_events", ["creator_id", "occurred_at"]
        )
        op.create_index(
            "idx_an_events_content_time", "analytics_events", ["content_id", "occurred_at"]
        )
        op.create_index(
            "idx_an_events_type_time", "analytics_events", ["event_type", "occurred_at"]
        )
        op.create_index(
            "idx_an_events_user_time", "analytics_events", ["user_id", "occurred_at"]
        )

    if "analytics_ingestion_errors" not in existing_tables:
        op.create_table(
            "analytics_ingestion_errors",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("actor_user_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("event_type", sa.String(64), nullable=False, server_default="UNKNOWN"),
            sa.Column("error_code", sa.String(50), nullable=False),
            sa.Column("reason", sa.String(255), nullable=False),
            sa.Column("surface", sa.String(30), nullable=False, server_default="UNKNOWN"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "idx_an_ingest_err_time", "analytics_ingestion_errors", ["created_at", "error_code"]
        )

    if "creator_hourly_stats" not in existing_tables:
        op.create_table(
            "creator_hourly_stats",
            sa.Column(
                "creator_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("stat_hour", sa.DateTime(timezone=True), primary_key=True),
            sa.Column("impressions_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("views_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("unique_viewers", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("watch_time_seconds", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("engagements_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("profile_visits", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("new_followers", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "content_daily_stats" not in existing_tables:
        op.create_table(
            "content_daily_stats",
            sa.Column(
                "content_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("posts.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("stat_date", sa.Date(), primary_key=True),
            sa.Column(
                "creator_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("impressions_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("views_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("unique_viewers", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("rewatches_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("watch_time_seconds", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("avg_watch_duration_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("completion_rate", sa.Float(), nullable=False, server_default="0"),
            sa.Column("likes_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("comments_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("shares_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("saves_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("clicks_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("retention_q1_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("retention_q2_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("retention_q3_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("retention_q4_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "idx_content_daily_creator_date", "content_daily_stats", ["creator_id", "stat_date"]
        )

    if "platform_daily_stats" not in existing_tables:
        op.create_table(
            "platform_daily_stats",
            sa.Column("stat_date", sa.Date(), primary_key=True),
            sa.Column("dau", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("wau", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("mau", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("published_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("impressions_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("views_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("engagements_count", sa.BigInteger(), nullable=False, server_default="0"),
            sa.Column("ingestion_errors_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "analytics_aggregation_jobs" not in existing_tables:
        op.create_table(
            "analytics_aggregation_jobs",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("job_type", sa.String(40), nullable=False),
            sa.Column("scope_key", sa.String(120), nullable=False),
            sa.Column("status", sa.String(25), nullable=False, server_default="RUNNING"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
            sa.Column("records_processed", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_an_jobs_type_status",
            "analytics_aggregation_jobs",
            ["job_type", "status", "started_at"],
        )

    if "analytics_export_jobs" not in existing_tables:
        op.create_table(
            "analytics_export_jobs",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "creator_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("status", sa.String(25), nullable=False, server_default="PROCESSING"),
            sa.Column("range_key", sa.String(20), nullable=False, server_default="28d"),
            sa.Column("start_date", sa.Date(), nullable=False),
            sa.Column("end_date", sa.Date(), nullable=False),
            sa.Column("file_key", sa.Text(), nullable=True),
            sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
            sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_an_exports_creator_time",
            "analytics_export_jobs",
            ["creator_id", "created_at"],
        )


def downgrade() -> None:
    existing_tables = _tables()
    for name in (
        "analytics_export_jobs",
        "analytics_aggregation_jobs",
        "platform_daily_stats",
        "content_daily_stats",
        "creator_hourly_stats",
        "analytics_ingestion_errors",
        "analytics_events",
    ):
        if name in existing_tables:
            op.drop_table(name)

    if "creator_daily_stats" in existing_tables:
        cols = _cols("creator_daily_stats")
        with op.batch_alter_table("creator_daily_stats") as batch_op:
            for col_name in (
                "returning_viewers",
                "published_count",
                "profile_visits",
                "net_follower_growth",
                "followers_lost",
                "saves_count",
                "completion_rate",
                "avg_watch_duration_ms",
                "rewatches_count",
                "unique_viewers",
                "impressions_count",
            ):
                if col_name in cols:
                    batch_op.drop_column(col_name)
