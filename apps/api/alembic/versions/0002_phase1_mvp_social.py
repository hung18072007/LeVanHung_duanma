"""Phase 1 MVP Social tables: users_auth, media_pipeline, social_feed, admin_panel

Revision ID: 0002_phase1_mvp_social
Revises: 0001_phase0_core
Create Date: 2026-12-01 08:05:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_phase1_mvp_social"
down_revision: str | Sequence[str] | None = "0001_phase0_core"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    is_pg = bind.dialect.name == "postgresql"
    json_type = postgresql.JSONB(astext_type=sa.Text()) if is_pg else sa.JSON()
    inet_type = postgresql.INET() if is_pg else sa.String(length=45)

    # 1. users_auth
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("username", sa.String(length=30), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=True),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("suspended_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deletion_requested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("username"),
    )
    op.create_index("idx_users_status", "users", ["status"], unique=False)

    op.create_table(
        "user_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("display_name", sa.String(length=60), nullable=False),
        sa.Column("bio", sa.String(length=160), nullable=False),
        sa.Column("website_url", sa.String(length=255), nullable=True),
        sa.Column("avatar_media_id", sa.Uuid(), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
        sa.Column("cover_media_id", sa.Uuid(), nullable=True),
        sa.Column("cover_url", sa.Text(), nullable=True),
        sa.Column("is_verified", sa.Boolean(), nullable=False),
        sa.Column("followers_count", sa.Integer(), nullable=False),
        sa.Column("following_count", sa.Integer(), nullable=False),
        sa.Column("posts_count", sa.Integer(), nullable=False),
        sa.Column("likes_received_count", sa.BigInteger(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index(
        "idx_profiles_followers_desc", "user_profiles", ["followers_count"], unique=False
    )

    op.create_table(
        "user_privacy_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("is_private_account", sa.Boolean(), nullable=False),
        sa.Column("who_can_comment", sa.String(length=20), nullable=False),
        sa.Column("who_can_message", sa.String(length=20), nullable=False),
        sa.Column("show_liked_posts", sa.Boolean(), nullable=False),
        sa.Column("show_online_status", sa.Boolean(), nullable=False),
        sa.Column("allow_ai_memory", sa.Boolean(), nullable=False),
        sa.Column("allow_personalized_feed", sa.Boolean(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )

    op.create_table(
        "oauth_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=30), nullable=False),
        sa.Column("provider_user_id", sa.String(length=255), nullable=False),
        sa.Column("provider_email", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider", "provider_user_id", name="uq_oauth_provider_sub"),
    )
    op.create_index("idx_oauth_user_id", "oauth_accounts", ["user_id"], unique=False)

    op.create_table(
        "auth_sessions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_family_id", sa.Uuid(), nullable=False),
        sa.Column("device_info", sa.String(length=255), nullable=True),
        sa.Column("ip_address", inet_type, nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("refresh_token_hash"),
    )
    op.create_index("idx_sessions_user_id", "auth_sessions", ["user_id"], unique=False)
    op.create_index("idx_sessions_family", "auth_sessions", ["token_family_id"], unique=False)

    op.create_table(
        "verification_tokens",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=30), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        "idx_verif_user_purpose", "verification_tokens", ["user_id", "purpose"], unique=False
    )

    op.create_table(
        "user_follows",
        sa.Column("follower_id", sa.Uuid(), nullable=False),
        sa.Column("following_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=15), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("follower_id <> following_id", name="ck_follows_not_self"),
        sa.ForeignKeyConstraint(["follower_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["following_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("follower_id", "following_id"),
    )
    op.create_index(
        "idx_follows_following",
        "user_follows",
        ["following_id", "status", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_follows_follower",
        "user_follows",
        ["follower_id", "status", "created_at"],
        unique=False,
    )

    op.create_table(
        "user_blocks",
        sa.Column("blocker_id", sa.Uuid(), nullable=False),
        sa.Column("blocked_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("blocker_id <> blocked_id", name="ck_blocks_not_self"),
        sa.ForeignKeyConstraint(["blocker_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["blocked_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("blocker_id", "blocked_id"),
    )
    op.create_index("idx_blocks_blocked", "user_blocks", ["blocked_id"], unique=False)

    # 2. media_pipeline
    op.create_table(
        "media_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("media_kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=25), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("declared_mime", sa.String(length=100), nullable=False),
        sa.Column("detected_mime", sa.String(length=100), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("processed_size_bytes", sa.BigInteger(), nullable=True),
        sa.Column("sha256_hash", sa.String(length=64), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("width", sa.Integer(), nullable=True),
        sa.Column("height", sa.Integer(), nullable=True),
        sa.Column("quarantine_key", sa.Text(), nullable=True),
        sa.Column("s3_upload_id", sa.Text(), nullable=True),
        sa.Column("hls_manifest_url", sa.Text(), nullable=True),
        sa.Column("mp4_fallback_url", sa.Text(), nullable=True),
        sa.Column("public_url", sa.Text(), nullable=True),
        sa.Column("thumbnail_url", sa.Text(), nullable=True),
        sa.Column("sprite_url", sa.Text(), nullable=True),
        sa.Column("variants_json", json_type, nullable=False),
        sa.Column("failure_reason", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_media_owner_status", "media_assets", ["owner_id", "status", "created_at"], unique=False
    )
    op.create_index("idx_media_sha256", "media_assets", ["sha256_hash"], unique=False)
    op.create_index("idx_media_cleanup", "media_assets", ["status", "expires_at"], unique=False)

    op.create_table(
        "media_upload_parts",
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("part_number", sa.Integer(), nullable=False),
        sa.Column("etag", sa.String(length=128), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("media_id", "part_number"),
    )

    # 3. social_feed
    op.create_table(
        "posts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("post_type", sa.String(length=15), nullable=False),
        sa.Column("caption", sa.Text(), nullable=False),
        sa.Column("visibility", sa.String(length=20), nullable=False),
        sa.Column("allow_comments", sa.Boolean(), nullable=False),
        sa.Column("is_sponsored", sa.Boolean(), nullable=False),
        sa.Column("moderation_status", sa.String(length=20), nullable=False),
        sa.Column("views_count", sa.BigInteger(), nullable=False),
        sa.Column("likes_count", sa.Integer(), nullable=False),
        sa.Column("comments_count", sa.Integer(), nullable=False),
        sa.Column("shares_count", sa.Integer(), nullable=False),
        sa.Column("bookmarks_count", sa.Integer(), nullable=False),
        sa.Column("engagement_score", sa.Float(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_posts_author_published", "posts", ["author_id", "published_at"], unique=False
    )
    op.create_index(
        "idx_posts_feed_score",
        "posts",
        ["moderation_status", "visibility", "engagement_score", "published_at"],
        unique=False,
    )

    op.create_table(
        "post_media",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("media_id", sa.Uuid(), nullable=False),
        sa.Column("sort_order", sa.SmallInteger(), nullable=False),
        sa.Column("alt_text", sa.String(length=300), nullable=True),
        sa.ForeignKeyConstraint(["media_id"], ["media_assets.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id", "media_id"),
    )
    op.create_index("idx_post_media_order", "post_media", ["post_id", "sort_order"], unique=False)

    op.create_table(
        "post_likes",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id", "user_id"),
    )
    op.create_index("idx_post_likes_user", "post_likes", ["user_id", "created_at"], unique=False)

    op.create_table(
        "post_bookmarks",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("collection_name", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id", "user_id"),
    )
    op.create_index("idx_bookmarks_user", "post_bookmarks", ["user_id", "created_at"], unique=False)

    op.create_table(
        "comments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=False),
        sa.Column("parent_comment_id", sa.Uuid(), nullable=True),
        sa.Column("reply_to_user_id", sa.Uuid(), nullable=True),
        sa.Column("content", sa.String(length=1000), nullable=False),
        sa.Column("likes_count", sa.Integer(), nullable=False),
        sa.Column("replies_count", sa.Integer(), nullable=False),
        sa.Column("is_pinned", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["parent_comment_id"], ["comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_comments_post_root",
        "comments",
        ["post_id", "is_pinned", "likes_count", "created_at"],
        unique=False,
    )
    op.create_index(
        "idx_comments_parent", "comments", ["parent_comment_id", "created_at"], unique=False
    )

    op.create_table(
        "comment_likes",
        sa.Column("comment_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["comment_id"], ["comments.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("comment_id", "user_id"),
    )

    op.create_table(
        "hashtags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tag_normalized", sa.String(length=100), nullable=False),
        sa.Column("display_tag", sa.String(length=100), nullable=False),
        sa.Column("posts_count", sa.BigInteger(), nullable=False),
        sa.Column("trend_score", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tag_normalized"),
    )
    op.create_index("idx_hashtags_trend", "hashtags", ["trend_score"], unique=False)

    op.create_table(
        "post_hashtags",
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("hashtag_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["hashtag_id"], ["hashtags.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("post_id", "hashtag_id"),
    )
    op.create_index(
        "idx_post_hashtags_tag", "post_hashtags", ["hashtag_id", "post_id"], unique=False
    )

    op.create_table(
        "watch_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("session_anon_id", sa.String(length=64), nullable=True),
        sa.Column("post_id", sa.Uuid(), nullable=False),
        sa.Column("watch_duration_ms", sa.Integer(), nullable=False),
        sa.Column("video_duration_ms", sa.Integer(), nullable=True),
        sa.Column("completion_rate", sa.Float(), nullable=False),
        sa.Column("source_feed", sa.String(length=30), nullable=False),
        sa.Column("watched_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["post_id"], ["posts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "idx_watch_user_history", "watch_events", ["user_id", "watched_at"], unique=False
    )
    op.create_index("idx_watch_post_time", "watch_events", ["post_id", "watched_at"], unique=False)

    # 4. admin_panel
    op.create_table(
        "content_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("reporter_id", sa.Uuid(), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("target_type", sa.String(length=20), nullable=False),
        sa.Column("target_id", sa.Uuid(), nullable=False),
        sa.Column("reason_code", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("ai_confidence", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("assigned_moderator_id", sa.Uuid(), nullable=True),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_moderator_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("idx_reports_queue", "content_reports", ["status", "created_at"], unique=False)
    op.create_index(
        "idx_reports_target", "content_reports", ["target_type", "target_id"], unique=False
    )

    if is_pg:
        op.execute(
            "CREATE INDEX idx_users_username_trgm ON users USING gin (username gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX idx_profiles_display_name_trgm ON user_profiles "
            "USING gin (display_name gin_trgm_ops)"
        )
        op.execute(
            "CREATE INDEX idx_hashtags_norm_trgm ON hashtags USING gin (tag_normalized gin_trgm_ops)"
        )


def downgrade() -> None:
    op.drop_index("idx_reports_target", table_name="content_reports")
    op.drop_index("idx_reports_queue", table_name="content_reports")
    op.drop_table("content_reports")

    op.drop_index("idx_watch_post_time", table_name="watch_events")
    op.drop_index("idx_watch_user_history", table_name="watch_events")
    op.drop_table("watch_events")

    op.drop_index("idx_post_hashtags_tag", table_name="post_hashtags")
    op.drop_table("post_hashtags")
    op.drop_index("idx_hashtags_trend", table_name="hashtags")
    op.drop_table("hashtags")

    op.drop_table("comment_likes")
    op.drop_index("idx_comments_parent", table_name="comments")
    op.drop_index("idx_comments_post_root", table_name="comments")
    op.drop_table("comments")

    op.drop_index("idx_bookmarks_user", table_name="post_bookmarks")
    op.drop_table("post_bookmarks")
    op.drop_index("idx_post_likes_user", table_name="post_likes")
    op.drop_table("post_likes")
    op.drop_index("idx_post_media_order", table_name="post_media")
    op.drop_table("post_media")
    op.drop_index("idx_posts_feed_score", table_name="posts")
    op.drop_index("idx_posts_author_published", table_name="posts")
    op.drop_table("posts")

    op.drop_table("media_upload_parts")
    op.drop_index("idx_media_cleanup", table_name="media_assets")
    op.drop_index("idx_media_sha256", table_name="media_assets")
    op.drop_index("idx_media_owner_status", table_name="media_assets")
    op.drop_table("media_assets")

    op.drop_index("idx_blocks_blocked", table_name="user_blocks")
    op.drop_table("user_blocks")
    op.drop_index("idx_follows_follower", table_name="user_follows")
    op.drop_index("idx_follows_following", table_name="user_follows")
    op.drop_table("user_follows")
    op.drop_index("idx_verif_user_purpose", table_name="verification_tokens")
    op.drop_table("verification_tokens")
    op.drop_index("idx_sessions_family", table_name="auth_sessions")
    op.drop_index("idx_sessions_user_id", table_name="auth_sessions")
    op.drop_table("auth_sessions")
    op.drop_index("idx_oauth_user_id", table_name="oauth_accounts")
    op.drop_table("oauth_accounts")
    op.drop_table("user_privacy_settings")
    op.drop_index("idx_profiles_followers_desc", table_name="user_profiles")
    op.drop_table("user_profiles")
    op.drop_index("idx_users_status", table_name="users")
    op.drop_table("users")
