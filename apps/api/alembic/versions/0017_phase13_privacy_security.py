"""Prompt 14 Privacy, Account Security, MFA, Data Export & Deletion

Revision ID: 0017_phase13_privacy_security
Revises: 0016_phase12_search_discovery
Create Date: 2026-12-07 09:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0017_phase13_privacy_security"
down_revision: str | Sequence[str] | None = "0016_phase12_search_discovery"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _cols(table_name: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table_name)}


def _json_type(is_pg: bool):
    return postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()


def _inet_type(is_pg: bool):
    return postgresql.INET() if is_pg else sa.String(64)


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    existing_tables = _tables()

    if "user_privacy_settings" in existing_tables:
        priv_cols = _cols("user_privacy_settings")
        with op.batch_alter_table("user_privacy_settings") as batch_op:
            if "who_can_mention" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "who_can_mention",
                        sa.String(20),
                        nullable=False,
                        server_default="EVERYONE",
                    )
                )
            if "who_can_tag" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "who_can_tag",
                        sa.String(20),
                        nullable=False,
                        server_default="EVERYONE",
                    )
                )
            if "who_can_follow" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "who_can_follow",
                        sa.String(20),
                        nullable=False,
                        server_default="EVERYONE",
                    )
                )
            if "who_can_add_to_group" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "who_can_add_to_group",
                        sa.String(20),
                        nullable=False,
                        server_default="EVERYONE",
                    )
                )
            if "show_activity_status" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "show_activity_status",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("true") if is_pg else sa.text("1"),
                    )
                )
            if "show_followers_list" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "show_followers_list",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("true") if is_pg else sa.text("1"),
                    )
                )
            if "show_following_list" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "show_following_list",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("true") if is_pg else sa.text("1"),
                    )
                )
            if "allow_profile_discovery" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "allow_profile_discovery",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("true") if is_pg else sa.text("1"),
                    )
                )
            if "default_post_visibility" not in priv_cols:
                batch_op.add_column(
                    sa.Column(
                        "default_post_visibility",
                        sa.String(20),
                        nullable=False,
                        server_default="PUBLIC",
                    )
                )

    if "auth_sessions" in existing_tables:
        sess_cols = _cols("auth_sessions")
        with op.batch_alter_table("auth_sessions") as batch_op:
            if "device_label" not in sess_cols:
                batch_op.add_column(sa.Column("device_label", sa.String(120), nullable=True))
            if "mfa_verified" not in sess_cols:
                batch_op.add_column(
                    sa.Column(
                        "mfa_verified",
                        sa.Boolean(),
                        nullable=False,
                        server_default=sa.text("true") if is_pg else sa.text("1"),
                    )
                )

    if "mfa_settings" not in existing_tables:
        op.create_table(
            "mfa_settings",
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("totp_secret_encrypted", sa.Text(), nullable=True),
            sa.Column("pending_secret_encrypted", sa.Text(), nullable=True),
            sa.Column("pending_created_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "is_enabled",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false") if is_pg else sa.text("0"),
            ),
            sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("last_verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "mfa_recovery_codes" not in existing_tables:
        op.create_table(
            "mfa_recovery_codes",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("code_hash", sa.String(64), nullable=False),
            sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("idx_mfa_recovery_user", "mfa_recovery_codes", ["user_id", "used_at"])

    if "account_security_events" not in existing_tables:
        op.create_table(
            "account_security_events",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("event_type", sa.String(50), nullable=False),
            sa.Column("severity", sa.String(15), nullable=False, server_default="INFO"),
            sa.Column("outcome", sa.String(20), nullable=False, server_default="SUCCESS"),
            sa.Column("device_summary", sa.String(160), nullable=True),
            sa.Column("ip_address", _inet_type(is_pg), nullable=True),
            sa.Column("metadata_json", _json_type(is_pg), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "idx_acc_sec_events_user_time", "account_security_events", ["user_id", "created_at"]
        )

    if "email_change_requests" not in existing_tables:
        op.create_table(
            "email_change_requests",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("new_email", sa.String(255), nullable=False),
            sa.Column("token_hash", sa.String(64), nullable=False),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("idx_email_change_user", "email_change_requests", ["user_id", "created_at"])

    if "data_export_requests" not in existing_tables:
        op.create_table(
            "data_export_requests",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("status", sa.String(25), nullable=False, server_default="QUEUED"),
            sa.Column("file_key", sa.Text(), nullable=True),
            sa.Column("file_size_bytes", sa.BigInteger(), nullable=True),
            sa.Column("includes_json", _json_type(is_pg), nullable=False),
            sa.Column("download_token_hash", sa.String(64), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_data_exports_user_time", "data_export_requests", ["user_id", "created_at"]
        )

    if "account_deletion_requests" not in existing_tables:
        op.create_table(
            "account_deletion_requests",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("status", sa.String(30), nullable=False, server_default="GRACE_PERIOD"),
            sa.Column("reason", sa.String(500), nullable=True),
            sa.Column("reauthenticated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("grace_period_ends_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "idx_acc_deletion_user_status", "account_deletion_requests", ["user_id", "status"]
        )

    if "data_deletion_jobs" not in existing_tables:
        op.create_table(
            "data_deletion_jobs",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column(
                "deletion_request_id",
                sa.Uuid(as_uuid=True),
                sa.ForeignKey("account_deletion_requests.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
            sa.Column("subsystem", sa.String(40), nullable=False),
            sa.Column("status", sa.String(25), nullable=False, server_default="PENDING"),
            sa.Column("records_affected", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("detail", sa.String(255), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_data_deletion_jobs_req", "data_deletion_jobs", ["deletion_request_id", "subsystem"]
        )

    if "data_retention_policies" not in existing_tables:
        op.create_table(
            "data_retention_policies",
            sa.Column("policy_key", sa.String(50), primary_key=True),
            sa.Column("data_category", sa.String(80), nullable=False),
            sa.Column("purpose", sa.String(255), nullable=False),
            sa.Column("retention_days", sa.Integer(), nullable=False),
            sa.Column("data_owner", sa.String(60), nullable=False),
            sa.Column("access_policy", sa.String(120), nullable=False),
            sa.Column("deletion_mechanism", sa.String(120), nullable=False),
            sa.Column(
                "legal_hold_exempt",
                sa.Boolean(),
                nullable=False,
                server_default=sa.text("false") if is_pg else sa.text("0"),
            ),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )

    if "privacy_audit_logs" not in existing_tables:
        op.create_table(
            "privacy_audit_logs",
            sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
            sa.Column("actor_id", sa.Uuid(as_uuid=True), nullable=True),
            sa.Column("target_id", sa.String(120), nullable=False),
            sa.Column("action", sa.String(60), nullable=False),
            sa.Column("outcome", sa.String(20), nullable=False, server_default="SUCCESS"),
            sa.Column("request_id", sa.String(64), nullable=True),
            sa.Column("ip_address", _inet_type(is_pg), nullable=True),
            sa.Column("metadata_json", _json_type(is_pg), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index(
            "idx_priv_audit_actor_time", "privacy_audit_logs", ["actor_id", "created_at"]
        )
        op.create_index("idx_priv_audit_action_time", "privacy_audit_logs", ["action", "created_at"])


def downgrade() -> None:
    existing_tables = _tables()
    for tbl in (
        "privacy_audit_logs",
        "data_retention_policies",
        "data_deletion_jobs",
        "account_deletion_requests",
        "data_export_requests",
        "email_change_requests",
        "account_security_events",
        "mfa_recovery_codes",
        "mfa_settings",
    ):
        if tbl in existing_tables:
            op.drop_table(tbl)

    if "auth_sessions" in existing_tables:
        sess_cols = _cols("auth_sessions")
        with op.batch_alter_table("auth_sessions") as batch_op:
            if "mfa_verified" in sess_cols:
                batch_op.drop_column("mfa_verified")
            if "device_label" in sess_cols:
                batch_op.drop_column("device_label")

    if "user_privacy_settings" in existing_tables:
        priv_cols = _cols("user_privacy_settings")
        with op.batch_alter_table("user_privacy_settings") as batch_op:
            for col in (
                "default_post_visibility",
                "allow_profile_discovery",
                "show_following_list",
                "show_followers_list",
                "show_activity_status",
                "who_can_add_to_group",
                "who_can_follow",
                "who_can_tag",
                "who_can_mention",
            ):
                if col in priv_cols:
                    batch_op.drop_column(col)
