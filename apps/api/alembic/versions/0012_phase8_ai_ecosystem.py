"""Prompt 09 VYRO AI Ecosystem: conversations, RAG chunks, memories, prompts & calendars

Revision ID: 0012_phase8_ai_ecosystem
Revises: 0011_phase7_video_editor_studio
Create Date: 2026-12-02 10:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012_phase8_ai_ecosystem"
down_revision: str | Sequence[str] | None = "0011_phase7_video_editor_studio"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _cols(table_name: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    return {c["name"] for c in insp.get_columns(table_name)}


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table_name: str) -> set[str]:
    insp = sa.inspect(op.get_bind())
    return {idx["name"] for idx in insp.get_indexes(table_name) if idx.get("name")}


def upgrade() -> None:
    th_cols = _cols("ai_threads")
    if "provider" not in th_cols:
        op.add_column(
            "ai_threads",
            sa.Column(
                "provider", sa.String(length=30), nullable=False, server_default="vyro_local"
            ),
        )
    if "model" not in th_cols:
        op.add_column(
            "ai_threads",
            sa.Column(
                "model", sa.String(length=80), nullable=False, server_default="vyro-assistant-v1"
            ),
        )
    if "status" not in th_cols:
        op.add_column(
            "ai_threads",
            sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        )
    if "is_pinned" not in th_cols:
        op.add_column(
            "ai_threads",
            sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default="0"),
        )
    if "summary_text" not in th_cols:
        op.add_column("ai_threads", sa.Column("summary_text", sa.Text(), nullable=True))
    if "metadata_json" not in th_cols:
        op.add_column(
            "ai_threads",
            sa.Column("metadata_json", sa.JSON(), nullable=False, server_default="{}"),
        )
    if "updated_at" not in th_cols:
        op.add_column(
            "ai_threads",
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
    op.execute(
        "UPDATE ai_threads SET updated_at = COALESCE(last_message_at, CURRENT_TIMESTAMP) "
        "WHERE updated_at IS NULL"
    )

    msg_cols = _cols("ai_messages")
    if "content_type" not in msg_cols:
        op.add_column(
            "ai_messages",
            sa.Column("content_type", sa.String(length=25), nullable=False, server_default="text"),
        )
    if "attachments_json" not in msg_cols:
        op.add_column(
            "ai_messages",
            sa.Column("attachments_json", sa.JSON(), nullable=False, server_default="[]"),
        )
    if "provider_used" not in msg_cols:
        op.add_column(
            "ai_messages",
            sa.Column(
                "provider_used", sa.String(length=30), nullable=False, server_default="vyro_local"
            ),
        )

    doc_cols = _cols("ai_knowledge_docs")
    with op.batch_alter_table("ai_knowledge_docs") as batch_op:
        if "owner_id" not in doc_cols:
            batch_op.add_column(sa.Column("owner_id", sa.Uuid(), nullable=True))
        if "media_id" not in doc_cols:
            batch_op.add_column(sa.Column("media_id", sa.Uuid(), nullable=True))
        if "visibility" not in doc_cols:
            batch_op.add_column(
                sa.Column(
                    "visibility", sa.String(length=20), nullable=False, server_default="PUBLIC"
                )
            )
        if "source_type" not in doc_cols:
            batch_op.add_column(
                sa.Column(
                    "source_type", sa.String(length=20), nullable=False, server_default="TEXT"
                )
            )
        if "status" not in doc_cols:
            batch_op.add_column(
                sa.Column("status", sa.String(length=20), nullable=False, server_default="READY")
            )
        if "created_at" not in doc_cols:
            batch_op.add_column(sa.Column("created_at", sa.DateTime(timezone=True), nullable=True))
    op.execute(
        "UPDATE ai_knowledge_docs SET created_at = CURRENT_TIMESTAMP WHERE created_at IS NULL"
    )
    if "idx_ai_docs_owner_vis" not in _indexes("ai_knowledge_docs"):
        op.create_index(
            "idx_ai_docs_owner_vis", "ai_knowledge_docs", ["owner_id", "visibility"], unique=False
        )

    existing_tables = _tables()
    if "ai_knowledge_chunks" not in existing_tables:
        op.create_table(
            "ai_knowledge_chunks",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("document_id", sa.Uuid(), nullable=False),
            sa.Column("chunk_index", sa.Integer(), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("embedding_json", sa.JSON(), nullable=False),
            sa.Column("metadata_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["document_id"], ["ai_knowledge_docs.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_chunks_doc_idx",
            "ai_knowledge_chunks",
            ["document_id", "chunk_index"],
            unique=False,
        )

    if "ai_user_memories" not in existing_tables:
        op.create_table(
            "ai_user_memories",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("memory_key", sa.String(length=80), nullable=False),
            sa.Column("memory_value", sa.Text(), nullable=False),
            sa.Column(
                "category", sa.String(length=30), nullable=False, server_default="preference"
            ),
            sa.Column("consented", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_memory_user", "ai_user_memories", ["user_id", "updated_at"], unique=False
        )

    if "ai_prompt_templates" not in existing_tables:
        op.create_table(
            "ai_prompt_templates",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("prompt_name", sa.String(length=80), nullable=False),
            sa.Column("version", sa.String(length=20), nullable=False, server_default="1.0"),
            sa.Column("description", sa.String(length=255), nullable=False, server_default=""),
            sa.Column("system_prompt", sa.Text(), nullable=False),
            sa.Column("variables_json", sa.JSON(), nullable=False),
            sa.Column("model_compatibility", sa.JSON(), nullable=False),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_prompts_name_active",
            "ai_prompt_templates",
            ["prompt_name", "is_active"],
            unique=False,
        )

    if "ai_content_calendars" not in existing_tables:
        op.create_table(
            "ai_content_calendars",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("title", sa.String(length=150), nullable=False),
            sa.Column("platform", sa.String(length=40), nullable=False, server_default="tiktok"),
            sa.Column("duration_days", sa.Integer(), nullable=False, server_default="7"),
            sa.Column("items_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_ai_calendar_user", "ai_content_calendars", ["user_id", "created_at"], unique=False
        )

    usage_cols = _cols("ai_usage_logs")
    if "request_id" not in usage_cols:
        op.add_column("ai_usage_logs", sa.Column("request_id", sa.String(length=64), nullable=True))
    if "latency_ms" not in usage_cols:
        op.add_column(
            "ai_usage_logs",
            sa.Column("latency_ms", sa.Integer(), nullable=False, server_default="0"),
        )
    if "status" not in usage_cols:
        op.add_column(
            "ai_usage_logs",
            sa.Column("status", sa.String(length=25), nullable=False, server_default="SUCCESS"),
        )


def downgrade() -> None:
    with op.batch_alter_table("ai_usage_logs") as batch_op:
        batch_op.drop_column("status")
        batch_op.drop_column("latency_ms")
        batch_op.drop_column("request_id")

    op.drop_index("idx_ai_calendar_user", table_name="ai_content_calendars")
    op.drop_table("ai_content_calendars")

    op.drop_index("idx_ai_prompts_name_active", table_name="ai_prompt_templates")
    op.drop_table("ai_prompt_templates")

    op.drop_index("idx_ai_memory_user", table_name="ai_user_memories")
    op.drop_table("ai_user_memories")

    op.drop_index("idx_ai_chunks_doc_idx", table_name="ai_knowledge_chunks")
    op.drop_table("ai_knowledge_chunks")

    op.drop_index("idx_ai_docs_owner_vis", table_name="ai_knowledge_docs")
    with op.batch_alter_table("ai_knowledge_docs") as batch_op:
        batch_op.drop_column("created_at")
        batch_op.drop_column("status")
        batch_op.drop_column("source_type")
        batch_op.drop_column("visibility")
        batch_op.drop_column("media_id")
        batch_op.drop_column("owner_id")

    with op.batch_alter_table("ai_messages") as batch_op:
        batch_op.drop_column("provider_used")
        batch_op.drop_column("attachments_json")
        batch_op.drop_column("content_type")

    with op.batch_alter_table("ai_threads") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("metadata_json")
        batch_op.drop_column("summary_text")
        batch_op.drop_column("is_pinned")
        batch_op.drop_column("status")
        batch_op.drop_column("model")
        batch_op.drop_column("provider")
