# VYRO SOCIAL — SOCIAL FEED ARCHITECTURE

## 1. Tổng quan Module (`apps/api/src/modules/social_feed/`)
Social Feed Core cung cấp toàn bộ hạ tầng đăng tải nội dung đa phương tiện, bảng tin cá nhân hóa MVP, đồ thị quan hệ Follow/Block và tương tác thời gian thực trên nền Modular Monolith:

```text
apps/api/src/modules/social_feed/
├── models.py     # Post, PostMedia, PostLike, PostBookmark, Comment, CommentLike, Hashtag, PostHashtag, WatchEvent, PostShare
├── schemas.py    # Pydantic v2 DTOs & validation (TEXT/IMAGE/VIDEO/MIXED, DRAFT/PUBLISHED)
├── ranking.py    # Configurable MVP Ranking Engine (Recency, Engagement, Relationship, Interest, Diversity, Quality)
├── service.py    # Business logic, permission checks, cursor pagination, anti-spam view/share
└── router.py     # FastAPI REST endpoints under /api/v1
```

## 2. Database Schema & Quan hệ
- **`posts`**: Lưu tác giả (`author_id`), `post_type` (`VIDEO`, `IMAGE`, `TEXT`, `MIXED`), `caption`, `visibility` (`PUBLIC`, `FOLLOWERS`, `PRIVATE`), `status` (`PUBLISHED`, `DRAFT`, `HIDDEN`, `DELETED`), `allow_comments`, các counter denormalized (`views_count`, `likes_count`, `comments_count`, `shares_count`, `bookmarks_count`), `engagement_score`, `published_at`, `deleted_at`.
- **`post_media`**: Liên kết `posts` ↔ `media_assets` (Media Pipeline S3/Local với Magic-byte inspection & EXIF strip), hỗ trợ thứ tự `sort_order` và `alt_text`.
- **`post_likes` / `post_bookmarks` / `comment_likes`**: Khóa chính tổng hợp `(post_id, user_id)` / `(comment_id, user_id)` chống trùng lặp ở mức DB constraint.
- **`comments`**: Bình luận 2 cấp (`parent_comment_id`, `reply_to_user_id`), hỗ trợ `is_pinned`, `likes_count`, `replies_count`, `updated_at`, `deleted_at`.
- **`hashtags` & `post_hashtags`**: Chuẩn hóa lowercase `tag_normalized` unique + giữ `display_tag`, đếm `posts_count` & `trend_score` chỉ tính bài công khai đã xuất bản.
- **`post_shares` & `watch_events`**: Ghi nhận chia sẻ có deduplication và sự kiện xem chống spam F5.

## 3. Bảo mật & Tích hợp Module
- **Auth & RBAC**: Tái sử dụng hoàn toàn `get_current_user`, `get_optional_user` và `has_permission(role, "moderation:delete_content")` từ `users_auth`.
- **Privacy & Block Isolation**: Mọi query feed, profile, comment, likes và share đều đi qua `_require_visible_post` và lọc `get_blocked_user_ids` + `is_private_account`.
- **Notifications**: Phát domain events `post.published`, `post.liked`, `post.commented`, `post.shared`, `user.followed` qua `event_bus`; lỗi gửi thông báo không làm rollback giao dịch bài viết.
