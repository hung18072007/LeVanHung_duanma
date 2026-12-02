"""Phase 4 AI Studio tables: ai_threads, ai_messages, ai_pending_actions, ai_knowledge_docs, ai_usage_logs

Revision ID: 0005_phase4_ai_studio
Revises: 0004_phase3_messaging_notif
Create Date: 2026-12-01 13:22:00
"""

from collections.abc import Sequence
from datetime import UTC, datetime

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from core_shared.database import generate_uuid7

revision: str = "0005_phase4_ai_studio"
down_revision: str | Sequence[str] | None = "0004_phase3_messaging_notif"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()

    op.create_table(
        "ai_threads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("agent_type", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("context_post_id", sa.Uuid(), nullable=True),
        sa.Column("memory_enabled", sa.Boolean(), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_ai_threads_user", "ai_threads", ["user_id", "last_message_at"], unique=False
    )

    op.create_table(
        "ai_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_data", json_type, nullable=False),
        sa.Column("tool_calls_json", json_type, nullable=False),
        sa.Column("model_used", sa.String(length=60), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["thread_id"], ["ai_threads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_ai_messages_thread", "ai_messages", ["thread_id", "created_at"], unique=False
    )

    op.create_table(
        "ai_pending_actions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(length=40), nullable=False),
        sa.Column("action_type", sa.String(length=40), nullable=False),
        sa.Column("payload_json", json_type, nullable=False),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=25), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["thread_id"], ["ai_threads.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_ai_pending_user_status",
        "ai_pending_actions",
        ["user_id", "status", "expires_at"],
        unique=False,
    )

    op.create_table(
        "ai_knowledge_docs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("doc_slug", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("chunk_text", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("doc_slug"),
    )

    op.create_table(
        "ai_usage_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("agent_name", sa.String(length=40), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("model", sa.String(length=60), nullable=False),
        sa.Column("tokens_in", sa.Integer(), nullable=False),
        sa.Column("tokens_out", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_ai_usage_user_day", "ai_usage_logs", ["user_id", "created_at"], unique=False
    )

    # Seed tri thức hướng dẫn sử dụng VYRO cho Support RAG
    docs_table = sa.table(
        "ai_knowledge_docs",
        sa.column("id", sa.Uuid()),
        sa.column("doc_slug", sa.String()),
        sa.column("title", sa.String()),
        sa.column("chunk_text", sa.Text()),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        docs_table,
        [
            {
                "id": generate_uuid7(),
                "doc_slug": "upload-limits",
                "title": "Giới hạn tải lên Video & Hình ảnh trên VYRO",
                "chunk_text": (
                    "Video hỗ trợ MP4, MOV, WebM tối đa 250MB, thời lượng tối đa 3 phút (180 giây), "
                    "độ phân giải tối đa 1080p. Ảnh hỗ trợ JPG, PNG, WEBP tối đa 20MB mỗi ảnh và tối đa 10 ảnh mỗi bài đăng. "
                    "Hệ thống hỗ trợ Chunk Upload 5MB và Resume nếu rớt mạng."
                ),
                "updated_at": now,
            },
            {
                "id": generate_uuid7(),
                "doc_slug": "creative-studio",
                "title": "Hướng dẫn dùng Camera, Photo Editor & Video Editor",
                "chunk_text": (
                    "Vào mục Tạo nội dung (/create) để mở Camera (/studio/camera), Photo Editor (/studio/photo) "
                    "hoặc Video Editor (/studio/video). Camera hỗ trợ quay nhiều đoạn, bộ lọc màu, làm đẹp và lưu nháp offline. "
                    "Video Editor hỗ trợ cắt ghép, tách đôi, thêm nhạc nền, điều chỉnh tốc độ 0.5x-2x và dùng Mẫu dựng sẵn."
                ),
                "updated_at": now,
            },
            {
                "id": generate_uuid7(),
                "doc_slug": "privacy-and-safety",
                "title": "Cài đặt quyền riêng tư, Chặn & Bộ nhớ AI",
                "chunk_text": (
                    "Trong Cài đặt (/settings), bạn có thể bật Tài khoản riêng tư, chọn ai được bình luận hoặc nhắn tin, "
                    "xóa lịch sử xem, tắt ghi nhớ hội thoại AI hoặc yêu cầu vô hiệu hóa / xóa tài khoản (ân hạn 30 ngày)."
                ),
                "updated_at": now,
            },
            {
                "id": generate_uuid7(),
                "doc_slug": "ai-hitl-safety",
                "title": "Cơ chế Xác nhận An toàn của AI Agent (HITL)",
                "chunk_text": (
                    "Mọi hành động thay đổi dữ liệu quan trọng như đăng bài, xóa bài, lên lịch đăng hoặc gửi tin nhắn "
                    "từ AI Agent đều phải đi qua thẻ Xác nhận. AI không bao giờ tự động đăng bài khi bạn chưa bấm Xác nhận."
                ),
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("idx_ai_usage_user_day", table_name="ai_usage_logs")
    op.drop_table("ai_usage_logs")
    op.drop_table("ai_knowledge_docs")
    op.drop_index("idx_ai_pending_user_status", table_name="ai_pending_actions")
    op.drop_table("ai_pending_actions")
    op.drop_index("idx_ai_messages_thread", table_name="ai_messages")
    op.drop_table("ai_messages")
    op.drop_index("idx_ai_threads_user", table_name="ai_threads")
    op.drop_table("ai_threads")
