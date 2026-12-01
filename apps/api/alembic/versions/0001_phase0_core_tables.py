"""Phase 0 core tables: system_configs and audit_logs

Revision ID: 0001_phase0_core
Revises:
Create Date: 2026-12-01 07:45:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_phase0_core"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"

    if is_pg:
        op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()
    inet_type = postgresql.INET() if is_pg else sa.String(length=45)

    op.create_table(
        "system_configs",
        sa.Column("config_key", sa.String(length=100), nullable=False),
        sa.Column("config_value_json", json_type, nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("config_key"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("target_type", sa.String(length=30), nullable=False),
        sa.Column("target_id", sa.String(length=100), nullable=False),
        sa.Column("diff_json", json_type, nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip_address", inet_type, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_audit_actor_time", "audit_logs", ["actor_id", "created_at"], unique=False)
    op.create_index("idx_audit_target", "audit_logs", ["target_type", "target_id"], unique=False)

    # Seed mặc định cấu hình giới hạn upload từ PRD (dùng bulk_insert tương thích cả PG JSONB và SQLite JSON)
    from datetime import UTC, datetime

    configs_table = sa.table(
        "system_configs",
        sa.column("config_key", sa.String),
        sa.column("config_value_json", json_type),
        sa.column("description", sa.Text),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    now = datetime.now(UTC)
    op.bulk_insert(
        configs_table,
        [
            {
                "config_key": "media.video.max_size_mb",
                "config_value_json": {"value": 250},
                "description": "Dung lượng video tối đa cho phép tải lên (MB)",
                "updated_at": now,
            },
            {
                "config_key": "media.video.max_duration_sec",
                "config_value_json": {"value": 180},
                "description": "Thời lượng video tối đa (giây)",
                "updated_at": now,
            },
            {
                "config_key": "media.video.max_height",
                "config_value_json": {"value": 1080},
                "description": "Độ phân giải chiều cao tối đa (px)",
                "updated_at": now,
            },
            {
                "config_key": "media.image.max_size_mb",
                "config_value_json": {"value": 20},
                "description": "Dung lượng mỗi ảnh tối đa (MB)",
                "updated_at": now,
            },
            {
                "config_key": "media.image.max_per_post",
                "config_value_json": {"value": 10},
                "description": "Số lượng ảnh tối đa mỗi bài đăng",
                "updated_at": now,
            },
        ],
    )


def downgrade() -> None:
    op.drop_index("idx_audit_target", table_name="audit_logs")
    op.drop_index("idx_audit_actor_time", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("system_configs")
