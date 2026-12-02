"""Prompt 11 Real-time Messaging & Notification Ecosystem: reactions, receipts, pins, edits, presence, preferences, push subscriptions & deliveries

Revision ID: 0014_phase10_messaging_notifications
Revises: 0013_phase9_ai_agents
Create Date: 2026-12-02 19:15:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014_phase10_messaging_notifications"
down_revision: str | Sequence[str] | None = "0013_phase9_ai_agents"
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
    existing_tables = _tables()

    # 1. Extend conversation_members
    if "conversation_members" in existing_tables:
        cols = _cols("conversation_members")
        with op.batch_alter_table("conversation_members") as batch_op:
            if "is_archived" not in cols:
                batch_op.add_column(
                    sa.Column("is_archived", sa.Boolean(), nullable=False, server_default=sa.false())
                )
            if "archived_at" not in cols:
                batch_op.add_column(sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
            if "is_pinned" not in cols:
                batch_op.add_column(
                    sa.Column("is_pinned", sa.Boolean(), nullable=False, server_default=sa.false())
                )
            if "pinned_at" not in cols:
                batch_op.add_column(sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True))

    # 2. Extend messages
    if "messages" in existing_tables:
        cols = _cols("messages")
        with op.batch_alter_table("messages") as batch_op:
            if "status" not in cols:
                batch_op.add_column(
                    sa.Column("status", sa.String(length=20), nullable=False, server_default="SENT")
                )
            if "forwarded_from_message_id" not in cols:
                batch_op.add_column(sa.Column("forwarded_from_message_id", sa.Uuid(), nullable=True))
            if "edited_at" not in cols:
                batch_op.add_column(sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True))
            if "unsent_at" not in cols:
                batch_op.add_column(sa.Column("unsent_at", sa.DateTime(timezone=True), nullable=True))
            if "deleted_for_user_ids" not in cols:
                batch_op.add_column(
                    sa.Column(
                        "deleted_for_user_ids",
                        json_type,
                        nullable=False,
                        server_default="[]",
                    )
                )

    # 3. Extend message_attachments
    if "message_attachments" in existing_tables:
        cols = _cols("message_attachments")
        with op.batch_alter_table("message_attachments") as batch_op:
            if "mime_type" not in cols:
                batch_op.add_column(sa.Column("mime_type", sa.String(length=100), nullable=True))
            if "duration_ms" not in cols:
                batch_op.add_column(sa.Column("duration_ms", sa.Integer(), nullable=True))

    # 4. Extend notifications
    if "notifications" in existing_tables:
        cols = _cols("notifications")
        idxs = _indexes("notifications")
        with op.batch_alter_table("notifications") as batch_op:
            if "category" not in cols:
                batch_op.add_column(
                    sa.Column("category", sa.String(length=30), nullable=False, server_default="SOCIAL")
                )
            if "dedup_key" not in cols:
                batch_op.add_column(sa.Column("dedup_key", sa.String(length=128), nullable=True))
            if "read_at" not in cols:
                batch_op.add_column(sa.Column("read_at", sa.DateTime(timezone=True), nullable=True))
        if "idx_notif_recipient_dedup" not in idxs:
            op.create_index(
                "idx_notif_recipient_dedup",
                "notifications",
                ["recipient_id", "dedup_key"],
                unique=False,
            )

    # 5. Create new messaging tables
    if "message_reactions" not in existing_tables:
        op.create_table(
            "message_reactions",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("message_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("emoji", sa.String(length=32), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("message_id", "user_id", "emoji", name="uq_msg_reaction_user_emoji"),
        )
        op.create_index("idx_msg_reactions_msg", "message_reactions", ["message_id"], unique=False)

    if "message_read_receipts" not in existing_tables:
        op.create_table(
            "message_read_receipts",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("message_id", sa.Uuid(), nullable=False),
            sa.Column("conversation_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("device_id", sa.String(length=80), nullable=True),
            sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("message_id", "user_id", name="uq_msg_receipt_msg_user"),
        )
        op.create_index(
            "idx_msg_receipts_conv_user",
            "message_read_receipts",
            ["conversation_id", "user_id"],
            unique=False,
        )

    if "message_pins" not in existing_tables:
        op.create_table(
            "message_pins",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("conversation_id", sa.Uuid(), nullable=False),
            sa.Column("message_id", sa.Uuid(), nullable=False),
            sa.Column("pinned_by", sa.Uuid(), nullable=True),
            sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["pinned_by"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("conversation_id", "message_id", name="uq_msg_pin_conv_msg"),
        )
        op.create_index(
            "idx_msg_pins_conv", "message_pins", ["conversation_id", "pinned_at"], unique=False
        )

    if "message_edits" not in existing_tables:
        op.create_table(
            "message_edits",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("message_id", sa.Uuid(), nullable=False),
            sa.Column("editor_id", sa.Uuid(), nullable=True),
            sa.Column("previous_body", sa.Text(), nullable=False),
            sa.Column("new_body", sa.Text(), nullable=False),
            sa.Column("edited_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["editor_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index("idx_msg_edits_msg", "message_edits", ["message_id", "edited_at"], unique=False)

    if "user_presence" not in existing_tables:
        op.create_table(
            "user_presence",
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("status", sa.String(length=20), nullable=False, server_default="OFFLINE"),
            sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("active_connections", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id"),
        )
        op.create_index(
            "idx_user_presence_status", "user_presence", ["status", "last_seen_at"], unique=False
        )

    # 6. Create new notification tables
    if "notification_preferences" not in existing_tables:
        op.create_table(
            "notification_preferences",
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("in_app_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("web_push_enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("mute_all_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("type_settings_json", json_type, nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id"),
        )

    if "device_subscriptions" not in existing_tables:
        op.create_table(
            "device_subscriptions",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("endpoint", sa.Text(), nullable=False),
            sa.Column("endpoint_hash", sa.String(length=64), nullable=False),
            sa.Column("p256dh_key", sa.Text(), nullable=False),
            sa.Column("auth_key", sa.Text(), nullable=False),
            sa.Column("device_label", sa.String(length=120), nullable=True),
            sa.Column("user_agent", sa.String(length=255), nullable=True),
            sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("user_id", "endpoint_hash", name="uq_device_sub_user_endpoint"),
        )
        op.create_index(
            "idx_device_sub_user_active",
            "device_subscriptions",
            ["user_id", "is_active"],
            unique=False,
        )

    if "notification_deliveries" not in existing_tables:
        op.create_table(
            "notification_deliveries",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("notification_id", sa.Uuid(), nullable=False),
            sa.Column("subscription_id", sa.Uuid(), nullable=True),
            sa.Column("channel", sa.String(length=20), nullable=False),
            sa.Column("status", sa.String(length=24), nullable=False, server_default="PENDING"),
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("http_status", sa.Integer(), nullable=True),
            sa.Column("error_message", sa.Text(), nullable=True),
            sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["notification_id"], ["notifications.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["subscription_id"], ["device_subscriptions.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
        op.create_index(
            "idx_notif_deliveries_notif",
            "notification_deliveries",
            ["notification_id", "channel"],
            unique=False,
        )


def downgrade() -> None:
    existing_tables = _tables()

    if "notification_deliveries" in existing_tables:
        op.drop_index("idx_notif_deliveries_notif", table_name="notification_deliveries")
        op.drop_table("notification_deliveries")
    if "device_subscriptions" in existing_tables:
        op.drop_index("idx_device_sub_user_active", table_name="device_subscriptions")
        op.drop_table("device_subscriptions")
    if "notification_preferences" in existing_tables:
        op.drop_table("notification_preferences")

    if "user_presence" in existing_tables:
        op.drop_index("idx_user_presence_status", table_name="user_presence")
        op.drop_table("user_presence")
    if "message_edits" in existing_tables:
        op.drop_index("idx_msg_edits_msg", table_name="message_edits")
        op.drop_table("message_edits")
    if "message_pins" in existing_tables:
        op.drop_index("idx_msg_pins_conv", table_name="message_pins")
        op.drop_table("message_pins")
    if "message_read_receipts" in existing_tables:
        op.drop_index("idx_msg_receipts_conv_user", table_name="message_read_receipts")
        op.drop_table("message_read_receipts")
    if "message_reactions" in existing_tables:
        op.drop_index("idx_msg_reactions_msg", table_name="message_reactions")
        op.drop_table("message_reactions")

    if "notifications" in existing_tables:
        idxs = _indexes("notifications")
        if "idx_notif_recipient_dedup" in idxs:
            op.drop_index("idx_notif_recipient_dedup", table_name="notifications")
        cols = _cols("notifications")
        with op.batch_alter_table("notifications") as batch_op:
            for col in ("read_at", "dedup_key", "category"):
                if col in cols:
                    batch_op.drop_column(col)

    if "message_attachments" in existing_tables:
        cols = _cols("message_attachments")
        with op.batch_alter_table("message_attachments") as batch_op:
            for col in ("duration_ms", "mime_type"):
                if col in cols:
                    batch_op.drop_column(col)

    if "messages" in existing_tables:
        cols = _cols("messages")
        with op.batch_alter_table("messages") as batch_op:
            for col in (
                "deleted_for_user_ids",
                "unsent_at",
                "edited_at",
                "forwarded_from_message_id",
                "status",
            ):
                if col in cols:
                    batch_op.drop_column(col)

    if "conversation_members" in existing_tables:
        cols = _cols("conversation_members")
        with op.batch_alter_table("conversation_members") as batch_op:
            for col in ("pinned_at", "is_pinned", "archived_at", "is_archived"):
                if col in cols:
                    batch_op.drop_column(col)
