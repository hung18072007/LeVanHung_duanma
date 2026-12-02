"""Prompt 10 VYRO Autonomous AI Agent System: agents, tools, tasks, steps, workflows, approvals, executions & audit

Revision ID: 0013_phase9_ai_agents
Revises: 0012_phase8_ai_ecosystem
Create Date: 2026-12-02 12:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013_phase9_ai_agents"
down_revision: str | Sequence[str] | None = "0012_phase8_ai_ecosystem"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    existing = _tables()

    if "ai_agents" not in existing:
        op.create_table(
            "ai_agents",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("display_name", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("version", sa.String(length=20), nullable=False, server_default="1.0.0"),
            sa.Column("capabilities_json", sa.JSON(), nullable=False),
            sa.Column("allowed_tools_json", sa.JSON(), nullable=False),
            sa.Column("configuration_json", sa.JSON(), nullable=False),
            sa.Column(
                "permission_scope", sa.String(length=64), nullable=False, server_default="USER"
            ),
            sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="60"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("name"),
        )
        op.create_index("idx_ai_agents_status", "ai_agents", ["status"], unique=False)

    if "ai_tools" not in existing:
        op.create_table(
            "ai_tools",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("name", sa.String(length=64), nullable=False),
            sa.Column("category", sa.String(length=32), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("input_schema_json", sa.JSON(), nullable=False),
            sa.Column("output_schema_json", sa.JSON(), nullable=False),
            sa.Column(
                "permission_scope", sa.String(length=64), nullable=False, server_default="ai:use"
            ),
            sa.Column("risk_level", sa.String(length=20), nullable=False, server_default="LOW"),
            sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("idempotent", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="30"),
            sa.Column("max_retries", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("enabled", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("name"),
        )
        op.create_index(
            "idx_ai_tools_enabled_cat", "ai_tools", ["enabled", "category"], unique=False
        )

    if "ai_workflows" not in existing:
        op.create_table(
            "ai_workflows",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("slug", sa.String(length=80), nullable=False),
            sa.Column("name", sa.String(length=120), nullable=False),
            sa.Column("description", sa.Text(), nullable=False),
            sa.Column("definition_json", sa.JSON(), nullable=False),
            sa.Column("version", sa.String(length=20), nullable=False, server_default="1.0.0"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("slug"),
        )
        op.create_index("idx_ai_workflows_status", "ai_workflows", ["status"], unique=False)

    if "ai_tasks" not in existing:
        op.create_table(
            "ai_tasks",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("conversation_id", sa.Uuid(), nullable=True),
            sa.Column("workflow_slug", sa.String(length=80), nullable=True),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("goal", sa.Text(), nullable=False),
            sa.Column("task_type", sa.String(length=30), nullable=False, server_default="GENERAL"),
            sa.Column("status", sa.String(length=25), nullable=False, server_default="PENDING"),
            sa.Column("priority", sa.Integer(), nullable=False, server_default="5"),
            sa.Column(
                "model", sa.String(length=80), nullable=False, server_default="vyro-assistant-v1"
            ),
            sa.Column("plan_json", sa.JSON(), nullable=False),
            sa.Column("memory_json", sa.JSON(), nullable=False),
            sa.Column("result_json", sa.JSON(), nullable=False),
            sa.Column("evaluation_json", sa.JSON(), nullable=False),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("max_steps", sa.Integer(), nullable=False, server_default="12"),
            sa.Column("max_budget_usd", sa.Float(), nullable=False, server_default="2.0"),
            sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("estimated_cost_usd", sa.Float(), nullable=False, server_default="0.0"),
            sa.Column(
                "execution_mode", sa.String(length=20), nullable=False, server_default="BACKGROUND"
            ),
            sa.Column("cancel_requested", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["conversation_id"], ["ai_threads.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_tasks_user_status",
            "ai_tasks",
            ["user_id", "status", "created_at"],
            unique=False,
        )
        op.create_index(
            "idx_ai_tasks_status_updated", "ai_tasks", ["status", "updated_at"], unique=False
        )

    if "ai_task_steps" not in existing:
        op.create_table(
            "ai_task_steps",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("task_id", sa.Uuid(), nullable=False),
            sa.Column("step_order", sa.Integer(), nullable=False),
            sa.Column("step_key", sa.String(length=64), nullable=False),
            sa.Column("title", sa.String(length=160), nullable=False),
            sa.Column("agent_name", sa.String(length=64), nullable=False),
            sa.Column("tool_name", sa.String(length=64), nullable=False),
            sa.Column("execution_group", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("depends_on_json", sa.JSON(), nullable=False),
            sa.Column("condition_expr", sa.String(length=120), nullable=True),
            sa.Column("requires_approval", sa.Boolean(), nullable=False, server_default="0"),
            sa.Column("input_json", sa.JSON(), nullable=False),
            sa.Column("output_json", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(length=25), nullable=False, server_default="PENDING"),
            sa.Column(
                "approval_status", sa.String(length=20), nullable=False, server_default="NONE"
            ),
            sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("max_retries", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["task_id"], ["ai_tasks.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_task_steps_task_order",
            "ai_task_steps",
            ["task_id", "step_order"],
            unique=False,
        )

    if "ai_approvals" not in existing:
        op.create_table(
            "ai_approvals",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("task_id", sa.Uuid(), nullable=False),
            sa.Column("step_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("action_type", sa.String(length=64), nullable=False),
            sa.Column("action_summary", sa.String(length=300), nullable=False),
            sa.Column("action_payload_json", sa.JSON(), nullable=False),
            sa.Column("impact_scope", sa.String(length=200), nullable=False, server_default=""),
            sa.Column("risk_level", sa.String(length=20), nullable=False, server_default="HIGH"),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
            sa.Column("decision_reason", sa.String(length=300), nullable=True),
            sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["step_id"], ["ai_task_steps.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["task_id"], ["ai_tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_approvals_user_status",
            "ai_approvals",
            ["user_id", "status", "expires_at"],
            unique=False,
        )
        op.create_index("idx_ai_approvals_task", "ai_approvals", ["task_id"], unique=False)

    if "ai_tool_executions" not in existing:
        op.create_table(
            "ai_tool_executions",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("task_id", sa.Uuid(), nullable=False),
            sa.Column("step_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("tool_name", sa.String(length=64), nullable=False),
            sa.Column("idempotency_key", sa.String(length=120), nullable=False),
            sa.Column("input_json", sa.JSON(), nullable=False),
            sa.Column("output_json", sa.JSON(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="SUCCESS"),
            sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["step_id"], ["ai_task_steps.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["task_id"], ["ai_tasks.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("idempotency_key"),
        )
        op.create_index(
            "idx_ai_tool_exec_task", "ai_tool_executions", ["task_id", "created_at"], unique=False
        )
        op.create_index(
            "idx_ai_tool_exec_tool", "ai_tool_executions", ["tool_name", "status"], unique=False
        )

    if "ai_agent_audit_logs" not in existing:
        op.create_table(
            "ai_agent_audit_logs",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=True),
            sa.Column("task_id", sa.Uuid(), nullable=True),
            sa.Column("actor_type", sa.String(length=20), nullable=False, server_default="SYSTEM"),
            sa.Column("action", sa.String(length=80), nullable=False),
            sa.Column("metadata_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["task_id"], ["ai_tasks.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_agent_audit_user",
            "ai_agent_audit_logs",
            ["user_id", "created_at"],
            unique=False,
        )
        op.create_index(
            "idx_ai_agent_audit_task",
            "ai_agent_audit_logs",
            ["task_id", "created_at"],
            unique=False,
        )


def downgrade() -> None:
    op.drop_index("idx_ai_agent_audit_task", table_name="ai_agent_audit_logs")
    op.drop_index("idx_ai_agent_audit_user", table_name="ai_agent_audit_logs")
    op.drop_table("ai_agent_audit_logs")

    op.drop_index("idx_ai_tool_exec_tool", table_name="ai_tool_executions")
    op.drop_index("idx_ai_tool_exec_task", table_name="ai_tool_executions")
    op.drop_table("ai_tool_executions")

    op.drop_index("idx_ai_approvals_task", table_name="ai_approvals")
    op.drop_index("idx_ai_approvals_user_status", table_name="ai_approvals")
    op.drop_table("ai_approvals")

    op.drop_index("idx_ai_task_steps_task_order", table_name="ai_task_steps")
    op.drop_table("ai_task_steps")

    op.drop_index("idx_ai_tasks_status_updated", table_name="ai_tasks")
    op.drop_index("idx_ai_tasks_user_status", table_name="ai_tasks")
    op.drop_table("ai_tasks")

    op.drop_index("idx_ai_workflows_status", table_name="ai_workflows")
    op.drop_table("ai_workflows")

    op.drop_index("idx_ai_tools_enabled_cat", table_name="ai_tools")
    op.drop_table("ai_tools")

    op.drop_index("idx_ai_agents_status", table_name="ai_agents")
    op.drop_table("ai_agents")
