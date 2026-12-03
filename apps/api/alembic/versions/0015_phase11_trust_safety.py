"""Prompt 12 Trust & Safety, Content Moderation, Anti-Spam, Enforcement & Appeals

Revision ID: 0015_phase11_trust_safety
Revises: 0014_phase10_messaging_notifications
Create Date: 2026-12-02 23:55:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015_phase11_trust_safety"
down_revision: str | Sequence[str] | None = "0014_phase10_messaging_notifications"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _cols(table_name: str) -> set[str]:
    return {c["name"] for c in sa.inspect(op.get_bind()).get_columns(table_name)}


def _indexes(table_name: str) -> set[str]:
    return {idx["name"] for idx in sa.inspect(op.get_bind()).get_indexes(table_name) if idx.get("name")}


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()
    inet_type = postgresql.INET() if is_pg else sa.String(length=45)
    existing = _tables()

    if "comments" in existing:
        c_cols = _cols("comments")
        if "moderation_status" not in c_cols:
            with op.batch_alter_table("comments") as batch_op:
                batch_op.add_column(
                    sa.Column(
                        "moderation_status",
                        sa.String(length=25),
                        nullable=False,
                        server_default="APPROVED",
                    )
                )

    if "user_mutes" not in existing:
        op.create_table(
            "user_mutes",
            sa.Column(
                "muter_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "muted_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("mute_posts", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("mute_stories", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "mute_notifications", sa.Boolean(), nullable=False, server_default=sa.true()
            ),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.CheckConstraint("muter_id <> muted_id", name="ck_mutes_not_self"),
        )
        op.create_index("idx_mutes_muted", "user_mutes", ["muted_id"])

    if "user_restrictions" not in existing:
        op.create_table(
            "user_restrictions",
            sa.Column(
                "restricter_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "restricted_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column("restrict_comments", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("restrict_messages", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "restrict_interactions", sa.Boolean(), nullable=False, server_default=sa.true()
            ),
            sa.Column("reason", sa.String(length=300), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.CheckConstraint("restricter_id <> restricted_id", name="ck_restrictions_not_self"),
        )
        op.create_index("idx_restrictions_restricted", "user_restrictions", ["restricted_id"])

    if "reports" not in existing:
        op.create_table(
            "reports",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "reporter_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("target_type", sa.String(length=20), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=False),
            sa.Column(
                "target_owner_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("category", sa.String(length=40), nullable=False),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
            sa.Column("priority", sa.String(length=15), nullable=False, server_default="MEDIUM"),
            sa.Column(
                "assigned_moderator_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "duplicate_of_report_id",
                sa.Uuid(),
                sa.ForeignKey("reports.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("internal_notes", sa.Text(), nullable=True),
            sa.Column("resolution_decision", sa.String(length=40), nullable=True),
            sa.Column("resolution_note", sa.Text(), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_safety_reports_status_prio", "reports", ["status", "priority", "created_at"]
        )
        op.create_index("idx_safety_reports_target", "reports", ["target_type", "target_id"])
        op.create_index("idx_safety_reports_reporter", "reports", ["reporter_id", "created_at"])

    if "report_evidence" not in existing:
        op.create_table(
            "report_evidence",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "report_id",
                sa.Uuid(),
                sa.ForeignKey("reports.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("evidence_type", sa.String(length=30), nullable=False),
            sa.Column("snapshot_json", json_type, nullable=False, server_default="{}"),
            sa.Column("media_asset_id", sa.Uuid(), nullable=True),
            sa.Column("storage_key", sa.Text(), nullable=True),
            sa.Column("retention_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index("idx_report_evidence_report", "report_evidence", ["report_id", "created_at"])

    if "moderation_policies" not in existing:
        op.create_table(
            "moderation_policies",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("policy_code", sa.String(length=60), unique=True, nullable=False),
            sa.Column("version", sa.String(length=20), nullable=False, server_default="v1.0"),
            sa.Column("title", sa.String(length=120), nullable=False),
            sa.Column("category", sa.String(length=40), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column(
                "severity_default", sa.String(length=20), nullable=False, server_default="MEDIUM"
            ),
            sa.Column("rules_json", json_type, nullable=False, server_default="{}"),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index("idx_mod_policy_active", "moderation_policies", ["is_active", "category"])

    if "moderation_tasks" not in existing:
        op.create_table(
            "moderation_tasks",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column("target_type", sa.String(length=20), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=False),
            sa.Column(
                "target_owner_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "report_id",
                sa.Uuid(),
                sa.ForeignKey("reports.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "policy_id",
                sa.Uuid(),
                sa.ForeignKey("moderation_policies.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("source", sa.String(length=25), nullable=False, server_default="AUTO_PIPELINE"),
            sa.Column("status", sa.String(length=25), nullable=False, server_default="PENDING"),
            sa.Column("priority", sa.String(length=15), nullable=False, server_default="MEDIUM"),
            sa.Column(
                "assigned_moderator_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("risk_level", sa.String(length=15), nullable=False, server_default="LOW"),
            sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("internal_notes", sa.Text(), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_mod_tasks_queue", "moderation_tasks", ["status", "priority", "created_at"]
        )
        op.create_index("idx_mod_tasks_target", "moderation_tasks", ["target_type", "target_id"])

    if "moderation_results" not in existing:
        op.create_table(
            "moderation_results",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "task_id",
                sa.Uuid(),
                sa.ForeignKey("moderation_tasks.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("target_type", sa.String(length=20), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=False),
            sa.Column(
                "pipeline_stage", sa.String(length=30), nullable=False, server_default="RISK_SCORING"
            ),
            sa.Column("decision", sa.String(length=30), nullable=False),
            sa.Column("category", sa.String(length=40), nullable=False, server_default="CLEAN"),
            sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
            sa.Column("severity", sa.String(length=15), nullable=False, server_default="LOW"),
            sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("detection_source", sa.String(length=20), nullable=False),
            sa.Column("recommended_action", sa.String(length=40), nullable=False),
            sa.Column("provider_name", sa.String(length=40), nullable=True),
            sa.Column("model_version", sa.String(length=60), nullable=True),
            sa.Column("policy_version", sa.String(length=30), nullable=False, server_default="v1.0"),
            sa.Column("cost_usd", sa.Float(), nullable=False, server_default="0"),
            sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("explanation", sa.Text(), nullable=True),
            sa.Column("signals_json", json_type, nullable=False, server_default="{}"),
            sa.Column("fallback_used", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("review_label", sa.String(length=25), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_mod_results_target", "moderation_results", ["target_type", "target_id", "created_at"]
        )
        op.create_index("idx_mod_results_task", "moderation_results", ["task_id"])

    if "moderation_actions" not in existing:
        op.create_table(
            "moderation_actions",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "task_id",
                sa.Uuid(),
                sa.ForeignKey("moderation_tasks.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "report_id",
                sa.Uuid(),
                sa.ForeignKey("reports.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("target_type", sa.String(length=20), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=False),
            sa.Column(
                "target_user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "actor_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("action_type", sa.String(length=40), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column(
                "policy_id",
                sa.Uuid(),
                sa.ForeignKey("moderation_policies.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("metadata_json", json_type, nullable=False, server_default="{}"),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_mod_actions_target", "moderation_actions", ["target_type", "target_id", "created_at"]
        )

    if "user_violations" not in existing:
        op.create_table(
            "user_violations",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "policy_id",
                sa.Uuid(),
                sa.ForeignKey("moderation_policies.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "report_id",
                sa.Uuid(),
                sa.ForeignKey("reports.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "action_id",
                sa.Uuid(),
                sa.ForeignKey("moderation_actions.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("enforcement_level", sa.String(length=35), nullable=False),
            sa.Column("target_type", sa.String(length=30), nullable=True),
            sa.Column("target_id", sa.Uuid(), nullable=True),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column("evidence_ref", sa.String(length=255), nullable=True),
            sa.Column(
                "moderator_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "starts_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("appeal_eligible", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_user_violations_user_status", "user_violations", ["user_id", "status", "created_at"]
        )

    if "user_suspensions" not in existing:
        op.create_table(
            "user_suspensions",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "violation_id",
                sa.Uuid(),
                sa.ForeignKey("user_violations.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("suspension_type", sa.String(length=20), nullable=False),
            sa.Column("reason", sa.Text(), nullable=False),
            sa.Column(
                "moderator_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "starts_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column(
                "lifted_by",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("lifted_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("lift_reason", sa.Text(), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_user_suspensions_active", "user_suspensions", ["user_id", "status", "ends_at"]
        )

    if "appeals" not in existing:
        op.create_table(
            "appeals",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "violation_id",
                sa.Uuid(),
                sa.ForeignKey("user_violations.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column(
                "report_id",
                sa.Uuid(),
                sa.ForeignKey("reports.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("target_type", sa.String(length=30), nullable=False),
            sa.Column("target_id", sa.Uuid(), nullable=True),
            sa.Column("reason_code", sa.String(length=40), nullable=False),
            sa.Column("explanation", sa.Text(), nullable=False),
            sa.Column("evidence_urls_json", json_type, nullable=False, server_default="[]"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("original_moderator_id", sa.Uuid(), nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index("idx_appeals_status_time", "appeals", ["status", "created_at"])
        op.create_index("idx_appeals_user", "appeals", ["user_id", "created_at"])

    if "appeal_reviews" not in existing:
        op.create_table(
            "appeal_reviews",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "appeal_id",
                sa.Uuid(),
                sa.ForeignKey("appeals.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column(
                "reviewer_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("decision", sa.String(length=20), nullable=False),
            sa.Column("decision_note", sa.Text(), nullable=False),
            sa.Column("restored_target", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column("restored_account", sa.Boolean(), nullable=False, server_default=sa.false()),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index("idx_appeal_reviews_appeal", "appeal_reviews", ["appeal_id", "created_at"])

    if "copyright_complaints" not in existing:
        op.create_table(
            "copyright_complaints",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "claimant_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("target_type", sa.String(length=20), nullable=False, server_default="POST"),
            sa.Column("target_id", sa.Uuid(), nullable=True),
            sa.Column("content_url", sa.Text(), nullable=False),
            sa.Column("work_title", sa.String(length=200), nullable=False),
            sa.Column("ownership_statement", sa.Text(), nullable=False),
            sa.Column("evidence_details", sa.Text(), nullable=True),
            sa.Column("status", sa.String(length=30), nullable=False, server_default="PENDING"),
            sa.Column(
                "assigned_moderator_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("resolution_note", sa.Text(), nullable=True),
            sa.Column("decision_history_json", json_type, nullable=False, server_default="[]"),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column(
                "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.create_index(
            "idx_copyright_status_time", "copyright_complaints", ["status", "created_at"]
        )
        op.create_index(
            "idx_copyright_claimant", "copyright_complaints", ["claimant_id", "created_at"]
        )

    if "spam_events" not in existing:
        op.create_table(
            "spam_events",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "user_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("ip_address", inet_type, nullable=True),
            sa.Column("session_id", sa.Uuid(), nullable=True),
            sa.Column("event_type", sa.String(length=40), nullable=False),
            sa.Column("severity", sa.String(length=15), nullable=False, server_default="LOW"),
            sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
            sa.Column("action_taken", sa.String(length=30), nullable=False, server_default="LOGGED"),
            sa.Column("signals_json", json_type, nullable=False, server_default="{}"),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index("idx_spam_events_user_time", "spam_events", ["user_id", "created_at"])
        op.create_index("idx_spam_events_type_time", "spam_events", ["event_type", "created_at"])

    if "moderation_audit_logs" not in existing:
        op.create_table(
            "moderation_audit_logs",
            sa.Column("id", sa.Uuid(), primary_key=True),
            sa.Column(
                "actor_id",
                sa.Uuid(),
                sa.ForeignKey("users.id", ondelete="SET NULL"),
                nullable=True,
            ),
            sa.Column("actor_role", sa.String(length=20), nullable=False, server_default="SYSTEM"),
            sa.Column("action", sa.String(length=60), nullable=False),
            sa.Column("target_type", sa.String(length=30), nullable=False),
            sa.Column("target_id", sa.String(length=100), nullable=False),
            sa.Column("diff_json", json_type, nullable=False, server_default="{}"),
            sa.Column("reason", sa.Text(), nullable=True),
            sa.Column("ip_address", inet_type, nullable=True),
            sa.Column(
                "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
            ),
        )
        op.create_index(
            "idx_mod_audit_actor_time", "moderation_audit_logs", ["actor_id", "created_at"]
        )
        op.create_index(
            "idx_mod_audit_target", "moderation_audit_logs", ["target_type", "target_id"]
        )


def downgrade() -> None:
    existing = _tables()
    for tbl in (
        "moderation_audit_logs",
        "spam_events",
        "copyright_complaints",
        "appeal_reviews",
        "appeals",
        "user_suspensions",
        "user_violations",
        "moderation_actions",
        "moderation_results",
        "moderation_tasks",
        "moderation_policies",
        "report_evidence",
        "reports",
        "user_restrictions",
        "user_mutes",
    ):
        if tbl in existing:
            op.drop_table(tbl)

    if "comments" in existing and "moderation_status" in _cols("comments"):
        with op.batch_alter_table("comments") as batch_op:
            batch_op.drop_column("moderation_status")
