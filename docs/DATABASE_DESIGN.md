# DATABASE DESIGN — VYRO SOCIAL ECOSYSTEM

**Hệ quản trị CSDL:** PostgreSQL 16 (Extensions: `pgcrypto`, `pg_trgm`, `pgvector`) + Redis 7 (Cache/Presence/Queue)  
**Quy ước chung:**
- **Primary Key:** Sử dụng `UUID` (chuẩn **UUIDv7** sinh ở tầng ứng dụng để vừa chống đoán ID tuần tự, vừa giữ tính thứ tự thời gian cho B-Tree Index).
- **Timestamp:** Toàn bộ dùng `TIMESTAMPTZ` (UTC).
- **Soft Delete:** Các thực thể chính (`users`, `posts`, `comments`, `conversations`) dùng `deleted_at TIMESTAMPTZ NULL` kết hợp Partial Index `WHERE deleted_at IS NULL`.

---

## 1. Sơ đồ Thực thể Kết hợp (ERD)

```mermaid
erDiagram
    users ||--|| user_profiles : "has_profile"
    users ||--|| user_privacy_settings : "has_privacy"
    users ||--o{ auth_sessions : "owns_sessions"
    users ||--o{ oauth_accounts : "links_oauth"
    users ||--o{ user_follows : "follower_or_following"
    users ||--o{ user_blocks : "blocker_or_blocked"

    users ||--o{ media_assets : "uploads"
    media_assets ||--o{ media_upload_parts : "chunked_into"
    users ||--o{ editor_projects : "creates_drafts"
    editor_projects }o--o| media_assets : "renders_to"

    users ||--o{ posts : "authors"
    posts ||--o{ post_media : "attaches"
    media_assets ||--o{ post_media : "referenced_in"
    posts ||--o{ post_likes : "receives"
    posts ||--o{ post_bookmarks : "saved_by"
    posts ||--o{ comments : "has"
    comments ||--o{ comments : "replies_to"
    comments ||--o{ comment_likes : "receives"
    posts }o--o{ hashtags : "tagged_via_post_hashtags"
    posts ||--o{ watch_events : "tracked_by"

    users ||--o{ conversations : "creates"
    conversations ||--o{ conversation_members : "has_members"
    users ||--o{ conversation_members : "joins"
    conversations ||--o{ messages : "contains"
    users ||--o{ messages : "sends"
    messages ||--o{ message_attachments : "includes"

    users ||--o{ ai_threads : "chats_in"
    ai_threads ||--o{ ai_messages : "contains"
    users ||--o{ ai_pending_actions : "confirms"
    users ||--o{ ai_usage_logs : "consumes"

    users ||--o{ notifications : "receives"
    users ||--o{ creator_daily_stats : "aggregates"
    users ||--o{ creator_wallets : "owns_wallet"
    creator_wallets ||--o{ wallet_ledger_entries : "records"
    users ||--o{ creator_subscriptions : "creator_or_subscriber"
    users ||--o{ commerce_products : "sells_future"
    posts ||--o{ post_product_tags : "tags_product"
    commerce_products ||--o{ post_product_tags : "tagged_in"

    users ||--o{ content_reports : "submits"
    users ||--o{ audit_logs : "performs_admin_action"
```

### Giải thích các Mối quan hệ Trọng tâm
1. **Định danh & Quan hệ Xã hội:** `users` tách biệt thông tin xác thực nhạy cảm với `user_profiles` (dữ liệu hiển thị công khai hay đọc nhiều) và `user_privacy_settings` (1-1). Quan hệ theo dõi (`user_follows`) và chặn (`user_blocks`) là quan hệ tự tham chiếu N-N giữa `users` với `users`.
2. **Media & Studio tách rời khỏi Bài đăng:** `media_assets` quản lý vòng đời file từ lúc khởi tạo Chunk Upload (`media_upload_parts`) -> Quét bảo mật -> FFmpeg Transcode -> CDN. Một `post` liên kết tới tối đa 10 `media_assets` thông qua bảng trung gian `post_media` (giữ thứ tự `sort_order`). `editor_projects` lưu cây timeline/layer JSON để chỉnh sửa lại bất kỳ lúc nào và xuất ra `media_assets`.
3. **Feed, Tương tác & Đề xuất:** `posts` hỗ trợ cả video, carousel ảnh và bài viết chữ (`post_type`). `comments` tự tham chiếu `parent_comment_id` (giới hạn hiển thị 2 cấp ở tầng nghiệp vụ). `watch_events` ghi lại lịch sử xem và tín hiệu hành vi phục vụ cả Lịch sử xem lẫn thuật toán đề xuất (kèm cột vector `embedding` trên `posts` khi kích hoạt `pgvector`).
4. **AI An toàn (HITL):** `ai_threads` & `ai_messages` lưu lịch sử Chatbot/Agent tách biệt theo người dùng. Mọi hành động nhạy cảm do Agent đề xuất không sửa thẳng vào `posts` hay `messages` mà tạo bản ghi ở `ai_pending_actions` chờ xác nhận.
5. **Creator Economy & Social Commerce Hooks:** `creator_wallets` + `wallet_ledger_entries` áp dụng mô hình **Sổ cái kép/Chỉ ghi thêm (Append-only Ledger)** không bao giờ sửa số dư trực tiếp thiếu dấu vết. `commerce_products` và `post_product_tags` liên kết sẵn với `posts` để tích hợp giỏ hàng/tiếp thị liên kết trong tương lai.

---

## 2. Chi tiết các Bảng Dữ liệu theo Phân hệ

### 2.1. Phân hệ Người dùng & Định danh (`users_auth`)

#### Bảng 1: `users`
- **Mục đích:** Lưu thông tin định danh lõi, trạng thái tài khoản và xác thực cơ bản.
- **Primary Key:** `id`
- **Foreign Keys:** Không có.
- **Quan hệ:** 1-1 với `user_profiles`, `user_privacy_settings`, `creator_wallets`; 1-N với `auth_sessions`, `oauth_accounts`, `posts`.
- **Cấu trúc trường:**

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID người dùng duy nhất |
| `email` | `VARCHAR(255)` | `UNIQUE, NOT NULL` | Email đăng nhập (chuẩn hóa lowercase) |
| `email_verified_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm xác thực email |
| `username` | `VARCHAR(30)` | `UNIQUE, NOT NULL` | Handle duy nhất (`@handle`, `[a-z0-9_.]`) |
| `password_hash` | `VARCHAR(255)` | `NULL` | Argon2id hash (`NULL` nếu chỉ dùng OAuth) |
| `role` | `VARCHAR(20)` | `NOT NULL DEFAULT 'USER'` | `USER`, `CREATOR`, `MODERATOR`, `ADMIN`, `SUPER_ADMIN` |
| `status` | `VARCHAR(20)` | `NOT NULL DEFAULT 'ACTIVE'` | `PENDING_VERIFY`, `ACTIVE`, `DEACTIVATED`, `SUSPENDED`, `BANNED`, `DELETED` |
| `suspended_until` | `TIMESTAMPTZ` | `NULL` | Mốc hết hạn tạm khóa |
| `deactivated_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm tự vô hiệu hóa |
| `deletion_requested_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm yêu cầu xóa vĩnh viễn (ân hạn 30 ngày) |
| `last_login_at` | `TIMESTAMPTZ` | `NULL` | Lần đăng nhập gần nhất |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm cập nhật |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Soft delete |

- **Indexes:** `idx_users_email` (UNIQUE), `idx_users_username_trgm` (`GIN` với `gin_trgm_ops` hỗ trợ tìm kiếm mờ), `idx_users_status` (`status`).

#### Bảng 2: `user_profiles`
- **Mục đích:** Dữ liệu hồ sơ công khai và các bộ đếm phi chuẩn hóa (denormalized counters) để đọc Feed/Profile siêu nhanh.
- **Primary Key:** `user_id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`, `avatar_media_id` -> `media_assets(id) ON DELETE SET NULL`, `cover_media_id` -> `media_assets(id) ON DELETE SET NULL`.
- **Quan hệ:** 1-1 với `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `user_id` | `UUID` | `PK, FK` | Tham chiếu `users.id` |
| `display_name` | `VARCHAR(60)` | `NOT NULL` | Tên hiển thị |
| `bio` | `VARCHAR(160)` | `DEFAULT ''` | Tiểu sử ngắn |
| `website_url` | `VARCHAR(255)` | `NULL` | Liên kết ngoài |
| `avatar_media_id` | `UUID` | `FK NULL` | Ảnh đại diện hiện tại |
| `avatar_url` | `TEXT` | `NULL` | Cache CDN URL ảnh đại diện |
| `cover_media_id` | `UUID` | `FK NULL` | Ảnh bìa hiện tại |
| `cover_url` | `TEXT` | `NULL` | Cache CDN URL ảnh bìa |
| `is_verified` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Tích xanh xác minh |
| `followers_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Tổng người theo dõi |
| `following_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Tổng đang theo dõi |
| `posts_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Tổng bài viết công khai |
| `likes_received_count` | `BIGINT` | `NOT NULL DEFAULT 0` | Tổng lượt thích nhận được |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Cập nhật gần nhất |

- **Indexes:** `idx_profiles_display_name_trgm` (`GIN gin_trgm_ops`), `idx_profiles_followers_desc` (`followers_count DESC`).

#### Bảng 3: `user_privacy_settings`
- **Mục đích:** Cấu hình quyền riêng tư tài khoản, tương tác và dữ liệu AI.
- **Primary Key:** `user_id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** 1-1 với `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `user_id` | `UUID` | `PK, FK` | Tham chiếu `users.id` |
| `is_private_account` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Tài khoản riêng tư (cần duyệt follow) |
| `who_can_comment` | `VARCHAR(20)` | `NOT NULL DEFAULT 'EVERYONE'` | `EVERYONE`, `FOLLOWERS`, `NO_ONE` |
| `who_can_message` | `VARCHAR(20)` | `NOT NULL DEFAULT 'EVERYONE'` | `EVERYONE`, `FOLLOWERS`, `MUTUAL`, `NO_ONE` |
| `show_liked_posts` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Hiển thị tab Đã thích trên Profile |
| `show_online_status` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Hiển thị trạng thái Online |
| `allow_ai_memory` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Cho phép AI Chatbot ghi nhớ ngữ cảnh |
| `allow_personalized_feed` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Cá nhân hóa Feed theo lịch sử xem |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Cập nhật gần nhất |

- **Indexes:** PK trên `user_id`.

#### Bảng 4: `oauth_accounts`
- **Mục đích:** Liên kết tài khoản đăng nhập bên thứ 3 (Google OAuth 2.0).
- **Primary Key:** `id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID liên kết |
| `user_id` | `UUID` | `FK NOT NULL` | Chủ sở hữu |
| `provider` | `VARCHAR(30)` | `NOT NULL` | `google` |
| `provider_user_id` | `VARCHAR(255)` | `NOT NULL` | `sub` ID từ Google |
| `provider_email` | `VARCHAR(255)` | `NULL` | Email từ Google |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm liên kết |

- **Indexes:** `uq_oauth_provider_sub` (`UNIQUE (provider, provider_user_id)`), `idx_oauth_user_id` (`user_id`).

#### Bảng 5: `auth_sessions`
- **Mục đích:** Quản lý phiên đăng nhập, Refresh Token Rotation và thu hồi thiết bị từ xa.
- **Primary Key:** `id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | Session ID (`jti` gốc) |
| `user_id` | `UUID` | `FK NOT NULL` | Người dùng |
| `refresh_token_hash` | `VARCHAR(64)` | `UNIQUE, NOT NULL` | SHA-256 của Refresh Token |
| `token_family_id` | `UUID` | `NOT NULL` | Phát hiện đánh cắp token (reuse detection) |
| `device_info` | `VARCHAR(255)` | `NULL` | User-Agent rút gọn |
| `ip_address` | `INET` | `NULL` | IP tạo phiên |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Hạn dùng phiên (30 ngày) |
| `revoked_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm thu hồi |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_sessions_user_active` (`user_id` WHERE `revoked_at IS NULL`), `idx_sessions_family` (`token_family_id`).

#### Bảng 6: `verification_tokens`
- **Mục đích:** Lưu OTP/Token xác thực email và đặt lại mật khẩu (dùng 1 lần, có TTL).
- **Primary Key:** `id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID token |
| `user_id` | `UUID` | `FK NOT NULL` | Người dùng |
| `purpose` | `VARCHAR(30)` | `NOT NULL` | `EMAIL_VERIFY`, `PASSWORD_RESET` |
| `token_hash` | `VARCHAR(64)` | `UNIQUE, NOT NULL` | SHA-256 của mã/token |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Thời hạn (15 phút) |
| `consumed_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm đã sử dụng |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_verif_user_purpose` (`user_id`, `purpose`).

#### Bảng 7: `user_follows`
- **Mục đích:** Lưu đồ thị theo dõi giữa người dùng (hỗ trợ cả tài khoản riêng tư).
- **Primary Key:** `(follower_id, following_id)`
- **Foreign Keys:** `follower_id` -> `users(id) ON DELETE CASCADE`, `following_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-N tự tham chiếu trên `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `follower_id` | `UUID` | `PK, FK` | Người đi theo dõi |
| `following_id` | `UUID` | `PK, FK` | Người được theo dõi |
| `status` | `VARCHAR(15)` | `NOT NULL DEFAULT 'ACCEPTED'` | `PENDING` (chờ duyệt), `ACCEPTED` |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm follow |

- **Indexes:** `idx_follows_following` (`following_id`, `status`, `created_at DESC`), `idx_follows_follower` (`follower_id`, `status`, `created_at DESC`). Constraint: `CHECK (follower_id <> following_id)`.

#### Bảng 8: `user_blocks`
- **Mục đích:** Lưu danh sách chặn người dùng.
- **Primary Key:** `(blocker_id, blocked_id)`
- **Foreign Keys:** `blocker_id` -> `users(id) ON DELETE CASCADE`, `blocked_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-N tự tham chiếu trên `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `blocker_id` | `UUID` | `PK, FK` | Người chặn |
| `blocked_id` | `UUID` | `PK, FK` | Người bị chặn |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm chặn |

- **Indexes:** `idx_blocks_blocked` (`blocked_id`).

---

### 2.2. Phân hệ Upload Media & Studio (`media_pipeline`, `studio`)

#### Bảng 9: `media_assets`
- **Mục đích:** Quản lý vòng đời toàn bộ file ảnh/video/âm thanh/tệp đính kèm, kết quả transcoding FFmpeg và CDN URL.
- **Primary Key:** `id`
- **Foreign Keys:** `owner_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `users`; 1-N với `media_upload_parts`, `post_media`, `message_attachments`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID tài nguyên media |
| `owner_id` | `UUID` | `FK NOT NULL` | Người tải lên |
| `media_kind` | `VARCHAR(20)` | `NOT NULL` | `VIDEO`, `IMAGE`, `AUDIO`, `DOCUMENT`, `AVATAR`, `COVER` |
| `status` | `VARCHAR(25)` | `NOT NULL DEFAULT 'INITIATED'` | `INITIATED`, `UPLOADING`, `QUEUED`, `PROCESSING`, `READY`, `FAILED`, `DELETED` |
| `original_filename` | `VARCHAR(255)` | `NOT NULL` | Tên file gốc (đã sanitize) |
| `declared_mime` | `VARCHAR(100)` | `NOT NULL` | MIME client khai báo |
| `detected_mime` | `VARCHAR(100)` | `NULL` | MIME thực tế từ Magic Bytes |
| `size_bytes` | `BIGINT` | `NOT NULL` | Dung lượng file gốc |
| `processed_size_bytes` | `BIGINT` | `NULL` | Tổng dung lượng sau nén/transcode |
| `sha256_hash` | `CHAR(64)` | `NULL` | Hash chống spam/trùng lặp |
| `duration_ms` | `INTEGER` | `NULL` | Thời lượng (ms) với Video/Audio |
| `width` | `INTEGER` | `NULL` | Chiều rộng (px) |
| `height` | `INTEGER` | `NULL` | Chiều cao (px) |
| `quarantine_key` | `TEXT` | `NULL` | Object Key ở bucket tạm |
| `s3_upload_id` | `TEXT` | `NULL` | S3 Multipart Upload ID |
| `hls_manifest_url` | `TEXT` | `NULL` | CDN URL file `.m3u8` (Video) |
| `mp4_fallback_url` | `TEXT` | `NULL` | CDN URL file `.mp4` nén (Video) |
| `public_url` | `TEXT` | `NULL` | CDN URL ảnh WebP/file |
| `thumbnail_url` | `TEXT` | `NULL` | CDN URL ảnh thu nhỏ |
| `sprite_url` | `TEXT` | `NULL` | CDN URL sprite preview tua video |
| `variants_json` | `JSONB` | `DEFAULT '{}'` | Chi tiết các độ phân giải (`1080p`, `720p`, `480p`) |
| `failure_reason` | `TEXT` | `NULL` | Lý do thất bại nếu `FAILED` |
| `expires_at` | `TIMESTAMPTZ` | `NULL` | Hạn dọn dẹp nếu upload dở dang |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm khởi tạo |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Cập nhật gần nhất |

- **Indexes:** `idx_media_owner_status` (`owner_id`, `status`, `created_at DESC`), `idx_media_sha256` (`sha256_hash`), `idx_media_cleanup` (`status`, `expires_at`).

#### Bảng 10: `media_upload_parts`
- **Mục đích:** Theo dõi từng chunk (part) của tiến trình Chunk/Resume Upload.
- **Primary Key:** `(media_id, part_number)`
- **Foreign Keys:** `media_id` -> `media_assets(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `media_assets`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `media_id` | `UUID` | `PK, FK` | ID media |
| `part_number` | `INTEGER` | `PK` | Số thứ tự chunk (1..N) |
| `etag` | `VARCHAR(128)` | `NOT NULL` | ETag từ S3/R2 trả về |
| `size_bytes` | `INTEGER` | `NOT NULL` | Dung lượng chunk |
| `uploaded_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm chunk hoàn tất |

- **Indexes:** PK trên `(media_id, part_number)`.

#### Bảng 11: `editor_projects`
- **Mục đích:** Lưu bản nháp và cấu trúc chỉnh sửa không phá hủy cho Camera, Photo Editor và Video Editor (Multi-layer NLE JSON).
- **Primary Key:** `id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`, `template_id` -> `video_templates(id) ON DELETE SET NULL`, `rendered_media_id` -> `media_assets(id) ON DELETE SET NULL`.
- **Quan hệ:** N-1 với `users`, `video_templates`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID dự án chỉnh sửa |
| `user_id` | `UUID` | `FK NOT NULL` | Chủ sở hữu |
| `project_type` | `VARCHAR(20)` | `NOT NULL` | `PHOTO`, `VIDEO`, `CAMERA_DRAFT` |
| `title` | `VARCHAR(120)` | `DEFAULT 'Bản nháp'` | Tên bản nháp |
| `aspect_ratio` | `VARCHAR(10)` | `NOT NULL DEFAULT '9:16'` | `9:16`, `3:4`, `1:1`, `16:9` |
| `timeline_json` | `JSONB` | `NOT NULL` | Project Graph JSON (tracks, clips, z_index, keyframes, filter params) |
| `template_id` | `UUID` | `FK NULL` | Nếu tạo từ Video Template |
| `render_status` | `VARCHAR(20)` | `NOT NULL DEFAULT 'DRAFT'` | `DRAFT`, `RENDERING`, `COMPLETED`, `FAILED` |
| `rendered_media_id` | `UUID` | `FK NULL` | Media đầu ra sau khi render |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Cập nhật gần nhất |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_editor_user_updated` (`user_id`, `updated_at DESC`).

#### Bảng 12: `video_templates`
- **Mục đích:** Lưu các mẫu video dựng sẵn (Templates) cho Video Editor.
- **Primary Key:** `id`
- **Foreign Keys:** `creator_id` -> `users(id) ON DELETE SET NULL`, `preview_media_id` -> `media_assets(id) ON DELETE SET NULL`.
- **Quan hệ:** 1-N với `editor_projects`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID mẫu video |
| `creator_id` | `UUID` | `FK NULL` | Tác giả mẫu (`NULL` nếu hệ thống) |
| `title` | `VARCHAR(100)` | `NOT NULL` | Tên template |
| `category` | `VARCHAR(40)` | `NOT NULL` | Danh mục (`vlog`, `product`, `travel`, `beat_sync`) |
| `slot_count` | `SMALLINT` | `NOT NULL` | Số lượng slot ảnh/video cần thay |
| `duration_ms` | `INTEGER` | `NOT NULL` | Tổng thời lượng mẫu |
| `template_graph_json` | `JSONB` | `NOT NULL` | Cấu trúc timeline & placeholder |
| `preview_media_id` | `UUID` | `FK NULL` | Video xem trước mẫu |
| `usage_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Số lần được sử dụng |
| `is_active` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Trạng thái phát hành |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_templates_active_usage` (`is_active`, `usage_count DESC`).

---

### 2.3. Phân hệ Social Feed, Tương tác & Đề xuất (`social_feed`)

#### Bảng 13: `posts`
- **Mục đích:** Lưu toàn bộ bài đăng (Video ngắn, Carousel ảnh, Văn bản) cùng bộ đếm tương tác và vector ngữ nghĩa.
- **Primary Key:** `id`
- **Foreign Keys:** `author_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `users`; 1-N với `post_media`, `comments`, `post_likes`, `post_bookmarks`, `watch_events`, `post_product_tags`; N-N với `hashtags`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID bài đăng |
| `author_id` | `UUID` | `FK NOT NULL` | Tác giả |
| `post_type` | `VARCHAR(15)` | `NOT NULL` | `VIDEO`, `IMAGE`, `TEXT` |
| `caption` | `TEXT` | `DEFAULT ''` | Nội dung văn bản/caption (tối đa 2200 ký tự) |
| `visibility` | `VARCHAR(20)` | `NOT NULL DEFAULT 'PUBLIC'` | `PUBLIC`, `FOLLOWERS`, `PRIVATE` |
| `allow_comments` | `BOOLEAN` | `NOT NULL DEFAULT TRUE` | Cho phép bình luận |
| `is_sponsored` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Đánh dấu bài tài trợ/quảng cáo |
| `moderation_status` | `VARCHAR(20)` | `NOT NULL DEFAULT 'APPROVED'` | `PENDING`, `APPROVED`, `FLAGGED`, `REMOVED` |
| `views_count` | `BIGINT` | `NOT NULL DEFAULT 0` | Lượt xem hợp lệ |
| `likes_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Lượt thích |
| `comments_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Tổng bình luận |
| `shares_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Lượt chia sẻ |
| `bookmarks_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Lượt lưu |
| `engagement_score` | `DOUBLE PRECISION` | `NOT NULL DEFAULT 0` | Điểm xếp hạng cho Feed For You |
| `search_vector` | `TSVECTOR` | `NULL` | Vector tìm kiếm Full-Text |
| `content_embedding` | `VECTOR(768)` | `NULL` | Vector ngữ nghĩa cho pgvector Recommendation (Phase 2+) |
| `published_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm xuất bản |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm cập nhật |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Soft delete |

- **Indexes:**
  - `idx_posts_author_published` (`author_id`, `published_at DESC` WHERE `deleted_at IS NULL`)
  - `idx_posts_feed_score` (`moderation_status`, `visibility`, `engagement_score DESC`, `published_at DESC` WHERE `deleted_at IS NULL`)
  - `idx_posts_search_fts` (`GIN (search_vector)`)
  - `idx_posts_embedding_hnsw` (`HNSW (content_embedding vector_cosine_ops)` khi kích hoạt Phase 2)

#### Bảng 14: `post_media`
- **Mục đích:** Gắn kết 1..10 `media_assets` vào một bài đăng theo đúng thứ tự.
- **Primary Key:** `(post_id, media_id)`
- **Foreign Keys:** `post_id` -> `posts(id) ON DELETE CASCADE`, `media_id` -> `media_assets(id) ON DELETE RESTRICT`.
- **Quan hệ:** N-N giữa `posts` và `media_assets`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `post_id` | `UUID` | `PK, FK` | Bài đăng |
| `media_id` | `UUID` | `PK, FK` | Tài nguyên media |
| `sort_order` | `SMALLINT` | `NOT NULL DEFAULT 0` | Thứ tự hiển thị (0..9) |
| `alt_text` | `VARCHAR(300)` | `NULL` | Mô tả ảnh hỗ trợ Accessibility/SEO |

- **Indexes:** `idx_post_media_order` (`post_id`, `sort_order`).

#### Bảng 15: `post_likes`
- **Mục đích:** Ghi nhận lượt thích bài đăng (chống trùng lặp bằng khóa chính kép).
- **Primary Key:** `(post_id, user_id)`
- **Foreign Keys:** `post_id` -> `posts(id) ON DELETE CASCADE`, `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-N giữa `posts` và `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `post_id` | `UUID` | `PK, FK` | Bài đăng |
| `user_id` | `UUID` | `PK, FK` | Người thích |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm thích |

- **Indexes:** `idx_post_likes_user` (`user_id`, `created_at DESC`) phục vụ tab "Đã thích" trên Profile.

#### Bảng 16: `post_bookmarks`
- **Mục đích:** Lưu bài viết yêu thích vào bộ sưu tập cá nhân.
- **Primary Key:** `(post_id, user_id)`
- **Foreign Keys:** `post_id` -> `posts(id) ON DELETE CASCADE`, `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-N giữa `posts` và `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `post_id` | `UUID` | `PK, FK` | Bài đăng |
| `user_id` | `UUID` | `PK, FK` | Người lưu |
| `collection_name` | `VARCHAR(50)` | `NOT NULL DEFAULT 'Tất cả'` | Tên thư mục lưu |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm lưu |

- **Indexes:** `idx_bookmarks_user` (`user_id`, `created_at DESC`).

#### Bảng 17: `comments`
- **Mục đích:** Bình luận và phản hồi (Reply) trên bài đăng.
- **Primary Key:** `id`
- **Foreign Keys:** `post_id` -> `posts(id) ON DELETE CASCADE`, `author_id` -> `users(id) ON DELETE CASCADE`, `parent_comment_id` -> `comments(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `posts`, `users`; tự tham chiếu 1-N qua `parent_comment_id`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID bình luận |
| `post_id` | `UUID` | `FK NOT NULL` | Bài đăng |
| `author_id` | `UUID` | `FK NOT NULL` | Người bình luận |
| `parent_comment_id` | `UUID` | `FK NULL` | `NULL` nếu là bình luận gốc |
| `reply_to_user_id` | `UUID` | `NULL` | Người được nhắc tên khi reply |
| `content` | `VARCHAR(1000)` | `NOT NULL` | Nội dung bình luận |
| `likes_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Lượt thích bình luận |
| `replies_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Số lượng phản hồi |
| `is_pinned` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Được tác giả bài viết ghim |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |
| `deleted_at` | `TIMESTAMPTZ` | `NULL` | Soft delete |

- **Indexes:** `idx_comments_post_root` (`post_id`, `is_pinned DESC`, `likes_count DESC`, `created_at DESC` WHERE `parent_comment_id IS NULL AND deleted_at IS NULL`), `idx_comments_parent` (`parent_comment_id`, `created_at ASC` WHERE `deleted_at IS NULL`).

#### Bảng 18: `comment_likes`
- **Mục đích:** Lưu lượt thích cho từng bình luận.
- **Primary Key:** `(comment_id, user_id)`
- **Foreign Keys:** `comment_id` -> `comments(id) ON DELETE CASCADE`, `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-N giữa `comments` và `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `comment_id` | `UUID` | `PK, FK` | Bình luận |
| `user_id` | `UUID` | `PK, FK` | Người thích |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm |

- **Indexes:** PK trên `(comment_id, user_id)`.

#### Bảng 19: `hashtags` & Bảng 20: `post_hashtags`
- **Mục đích:** Chuẩn hóa `#hashtag` phục vụ tìm kiếm, trang chủ đề và xếp hạng xu hướng.
- **Primary Key:** `hashtags.id`, `post_hashtags(post_id, hashtag_id)`.
- **Foreign Keys:** `post_hashtags.post_id` -> `posts(id) ON DELETE CASCADE`, `post_hashtags.hashtag_id` -> `hashtags(id) ON DELETE CASCADE`.

| Bảng | Trường chính | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- | :--- |
| `hashtags` | `id`, `tag_normalized` (`VARCHAR(100) UNIQUE`), `display_tag`, `posts_count` (`BIGINT`), `trend_score` (`DOUBLE`), `created_at` | `UUID, VARCHAR, BIGINT` | Lưu từ khóa hashtag đã chuẩn hóa lowercase |
| `post_hashtags` | `post_id`, `hashtag_id` | `UUID, UUID` | Liên kết N-N bài đăng và hashtag |

- **Indexes:** `idx_hashtags_norm_trgm` (`GIN gin_trgm_ops`), `idx_hashtags_trend` (`trend_score DESC`), `idx_post_hashtags_tag` (`hashtag_id`, `post_id`).

#### Bảng 21: `watch_events`
- **Mục đích:** Ghi nhận lịch sử xem của người dùng và tín hiệu hành vi chi tiết cho thuật toán đề xuất & Creator Analytics.
- **Primary Key:** `id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE SET NULL`, `post_id` -> `posts(id) ON DELETE CASCADE`.
- **Quan hệ:** N-1 với `users` và `posts`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID sự kiện xem |
| `user_id` | `UUID` | `FK NULL` | Người xem (`NULL` nếu khách vãng lai) |
| `session_anon_id` | `VARCHAR(64)` | `NULL` | ID phiên ẩn danh nếu chưa đăng nhập |
| `post_id` | `UUID` | `FK NOT NULL` | Bài viết/video được xem |
| `watch_duration_ms` | `INTEGER` | `NOT NULL DEFAULT 0` | Thời gian xem thực tế |
| `video_duration_ms` | `INTEGER` | `NULL` | Tổng thời lượng video |
| `completion_rate` | `REAL` | `NOT NULL DEFAULT 0` | Tỷ lệ hoàn thành (`0.0` .. `1.0+` nếu xem lại) |
| `source_feed` | `VARCHAR(30)` | `NOT NULL` | `FOR_YOU`, `FOLLOWING`, `PROFILE`, `SEARCH`, `SHARE` |
| `watched_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm ghi nhận |

- **Indexes:** `idx_watch_user_history` (`user_id`, `watched_at DESC`), `idx_watch_post_time` (`post_id`, `watched_at DESC`). *(Ghi chú mở rộng: Phân vùng theo tháng `PARTITION BY RANGE (watched_at)` khi vượt 50 triệu dòng).*

---

### 2.4. Phân hệ Nhắn tin & Thông báo (`messaging`, `notifications`)

#### Bảng 22: `conversations`
- **Mục đích:** Đại diện cho phòng chat 1-1 hoặc nhóm chat.
- **Primary Key:** `id`
- **Foreign Keys:** `created_by` -> `users(id) ON DELETE SET NULL`, `avatar_media_id` -> `media_assets(id) ON DELETE SET NULL`.
- **Quan hệ:** 1-N với `conversation_members`, `messages`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID hội thoại |
| `conv_type` | `VARCHAR(15)` | `NOT NULL` | `DIRECT`, `GROUP` |
| `direct_pair_key` | `VARCHAR(80)` | `UNIQUE NULL` | `min(u1,u2):max(u1,u2)` để chống tạo trùng chat 1-1 |
| `title` | `VARCHAR(100)` | `NULL` | Tên nhóm (nếu `GROUP`) |
| `avatar_media_id` | `UUID` | `FK NULL` | Ảnh đại diện nhóm |
| `created_by` | `UUID` | `FK NULL` | Người tạo |
| `last_message_id` | `UUID` | `NULL` | Tin nhắn cuối cùng (để render inbox nhanh) |
| `last_message_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm tin nhắn cuối |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_conv_last_msg` (`last_message_at DESC`).

#### Bảng 23: `conversation_members`
- **Mục đích:** Thành viên phòng chat, vai trò, vị trí đã đọc (`last_read_message_id`) và cài đặt tắt thông báo.
- **Primary Key:** `(conversation_id, user_id)`
- **Foreign Keys:** `conversation_id` -> `conversations(id) ON DELETE CASCADE`, `user_id` -> `users(id) ON DELETE CASCADE`.
- **Quan hệ:** N-N giữa `conversations` và `users`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `conversation_id` | `UUID` | `PK, FK` | Hội thoại |
| `user_id` | `UUID` | `PK, FK` | Thành viên |
| `member_role` | `VARCHAR(15)` | `NOT NULL DEFAULT 'MEMBER'` | `OWNER`, `ADMIN`, `MEMBER` |
| `last_read_message_id` | `UUID` | `NULL` | Mốc tin nhắn đã xem |
| `last_read_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm đã xem |
| `muted_until` | `TIMESTAMPTZ` | `NULL` | Tắt thông báo tới thời điểm |
| `joined_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tham gia |
| `left_at` | `TIMESTAMPTZ` | `NULL` | Rời nhóm |

- **Indexes:** `idx_conv_members_user` (`user_id`, `conversation_id` WHERE `left_at IS NULL`).

#### Bảng 24: `messages` & Bảng 25: `message_attachments`
- **Mục đích:** Lưu nội dung tin nhắn, tin nhắn trả lời, chia sẻ bài viết và file đính kèm (ảnh, video, tài liệu).
- **Primary Key:** `messages.id`, `message_attachments.id`.
- **Foreign Keys:** `messages.conversation_id` -> `conversations(id) ON DELETE CASCADE`, `messages.sender_id` -> `users(id) ON DELETE SET NULL`, `messages.shared_post_id` -> `posts(id) ON DELETE SET NULL`, `message_attachments.message_id` -> `messages(id) ON DELETE CASCADE`, `message_attachments.media_id` -> `media_assets(id) ON DELETE RESTRICT`.

| Bảng | Các trường chính | Mô tả |
| :--- | :--- | :--- |
| `messages` | `id (UUID PK)`, `conversation_id (FK)`, `sender_id (FK)`, `message_type (TEXT/MEDIA/FILE/POST_SHARE/SYSTEM)`, `body (TEXT)`, `reply_to_message_id (UUID NULL)`, `shared_post_id (FK NULL)`, `client_msg_id (UUID)`, `created_at`, `deleted_at` | `client_msg_id` giúp chống gửi trùng tin nhắn khi mạng chập chờn (`UNIQUE(sender_id, client_msg_id)`). |
| `message_attachments` | `id (UUID PK)`, `message_id (FK)`, `media_id (FK)`, `attachment_kind (IMAGE/VIDEO/FILE)`, `file_name`, `size_bytes` | Gắn nhiều ảnh/file vào một tin nhắn. |

- **Indexes:** `idx_messages_conv_time` (`conversation_id`, `created_at DESC` WHERE `deleted_at IS NULL`), `uq_messages_idempotency` (`UNIQUE (sender_id, client_msg_id)`).

#### Bảng 26: `notifications`
- **Mục đích:** Lưu thông báo hệ thống và tương tác xã hội (Like, Comment, Follow, Mention, Media Ready, AI Action, Moderation).
- **Primary Key:** `id`
- **Foreign Keys:** `recipient_id` -> `users(id) ON DELETE CASCADE`, `actor_id` -> `users(id) ON DELETE SET NULL`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID thông báo |
| `recipient_id` | `UUID` | `FK NOT NULL` | Người nhận |
| `actor_id` | `UUID` | `FK NULL` | Người gây ra hành động |
| `notif_type` | `VARCHAR(35)` | `NOT NULL` | `FOLLOW`, `POST_LIKE`, `COMMENT`, `REPLY`, `MENTION`, `MEDIA_READY`, `SYSTEM`, `MONETIZATION` |
| `entity_type` | `VARCHAR(30)` | `NULL` | `post`, `comment`, `user`, `ai_action` |
| `entity_id` | `UUID` | `NULL` | ID đối tượng liên quan |
| `payload_json` | `JSONB` | `DEFAULT '{}'` | Dữ liệu hiển thị rút gọn (preview text, thumb) |
| `is_read` | `BOOLEAN` | `NOT NULL DEFAULT FALSE` | Đã đọc chưa |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_notif_recipient_unread` (`recipient_id`, `is_read`, `created_at DESC`).

---

### 2.5. Phân hệ AI Chatbot & AI Agent (`ai_studio`)

#### Bảng 27: `ai_threads` & Bảng 28: `ai_messages`
- **Mục đích:** Quản lý phiên trò chuyện với AI Chatbot hoặc AI Agent cụ thể, tách biệt hoàn toàn theo quyền sở hữu người dùng.
- **Primary Key:** `ai_threads.id`, `ai_messages.id`.
- **Foreign Keys:** `ai_threads.user_id` -> `users(id) ON DELETE CASCADE`, `ai_messages.thread_id` -> `ai_threads(id) ON DELETE CASCADE`.

| Bảng | Các trường chính | Mô tả |
| :--- | :--- | :--- |
| `ai_threads` | `id (UUID PK)`, `user_id (FK)`, `agent_type (CHATBOT/CONTENT/VIDEO/CAPTION/HASHTAG/CREATOR/ANALYTICS/SUPPORT)`, `title`, `context_post_id (UUID NULL)`, `memory_enabled (BOOLEAN)`, `last_message_at`, `created_at`, `deleted_at` | Phân biệt thread của Chatbot chung hay Studio Agent chuyên sâu. |
| `ai_messages` | `id (UUID PK)`, `thread_id (FK)`, `role (USER/ASSISTANT/TOOL)`, `content (TEXT)`, `structured_data (JSONB)`, `tool_calls_json (JSONB)`, `model_used (VARCHAR)`, `tokens_in (INT)`, `tokens_out (INT)`, `created_at` | Lưu tin nhắn, kết quả có cấu trúc (bộ hashtag, lịch đăng bài) và chi phí token. |

- **Indexes:** `idx_ai_threads_user` (`user_id`, `last_message_at DESC`), `idx_ai_messages_thread` (`thread_id`, `created_at ASC`).

#### Bảng 29: `ai_pending_actions`
- **Mục đích:** Cổng xác nhận **Human-in-the-Loop (HITL)** — đảm bảo Agent không bao giờ tự đăng bài, xóa bài hay gửi tin nhắn khi chưa được người dùng xác nhận.
- **Primary Key:** `id`
- **Foreign Keys:** `user_id` -> `users(id) ON DELETE CASCADE`, `thread_id` -> `ai_threads(id) ON DELETE CASCADE`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID hành động chờ duyệt |
| `user_id` | `UUID` | `FK NOT NULL` | Người dùng có quyền xác nhận |
| `thread_id` | `UUID` | `FK NOT NULL` | Phiên AI đề xuất |
| `agent_name` | `VARCHAR(40)` | `NOT NULL` | Tên Agent đề xuất |
| `action_type` | `VARCHAR(40)` | `NOT NULL` | `PUBLISH_POST`, `DELETE_POST`, `SEND_MESSAGE`, `SCHEDULE_POST`, `UPDATE_PRIVACY` |
| `payload_json` | `JSONB` | `NOT NULL` | Tham số chính xác sẽ thực thi |
| `summary_text` | `TEXT` | `NOT NULL` | Mô tả dễ hiểu hiển thị trên nút xác nhận |
| `status` | `VARCHAR(25)` | `NOT NULL DEFAULT 'AWAITING_CONFIRMATION'` | `AWAITING_CONFIRMATION`, `CONFIRMED`, `REJECTED`, `EXECUTED`, `EXPIRED`, `FAILED` |
| `expires_at` | `TIMESTAMPTZ` | `NOT NULL` | Tự hết hạn sau 10 phút |
| `confirmed_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm user bấm xác nhận |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm đề xuất |

- **Indexes:** `idx_ai_pending_user_status` (`user_id`, `status`, `expires_at`).

#### Bảng 30: `ai_knowledge_docs` & Bảng 31: `ai_usage_logs`
- **Mục đích:** `ai_knowledge_docs` lưu tài liệu hướng dẫn VYRO được chunk & nhúng vector (`pgvector`) cho Support Chatbot RAG; `ai_usage_logs` theo dõi quota và chi phí LLM theo người dùng/ngày.
- **Primary Key:** `id`.
- **Foreign Keys:** `ai_usage_logs.user_id` -> `users(id) ON DELETE CASCADE`.

| Bảng | Các trường chính | Mô tả |
| :--- | :--- | :--- |
| `ai_knowledge_docs` | `id (UUID PK)`, `doc_slug (VARCHAR)`, `title`, `chunk_text (TEXT)`, `embedding (VECTOR(768))`, `updated_at` | Kho tri thức RAG cho hướng dẫn sử dụng app. |
| `ai_usage_logs` | `id (UUID PK)`, `user_id (FK)`, `agent_name`, `provider`, `model`, `tokens_in`, `tokens_out`, `estimated_cost_usd (NUMERIC(10,6))`, `created_at` | Giám sát chi phí và rate limit theo user. |

- **Indexes:** `idx_ai_kb_hnsw` (`HNSW (embedding vector_cosine_ops)`), `idx_ai_usage_user_day` (`user_id`, `created_at DESC`).

---

### 2.6. Phân hệ Creator Economy & Social Commerce Hooks (`creator_economy`, `commerce`)

#### Bảng 32: `creator_daily_stats`
- **Mục đích:** Bảng tổng hợp số liệu theo ngày cho Creator Dashboard (tránh query đếm trực tiếp trên hàng triệu dòng `watch_events`).
- **Primary Key:** `(creator_id, stat_date)`
- **Foreign Keys:** `creator_id` -> `users(id) ON DELETE CASCADE`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `creator_id` | `UUID` | `PK, FK` | Nhà sáng tạo |
| `stat_date` | `DATE` | `PK` | Ngày thống kê (UTC) |
| `views_count` | `BIGINT` | `NOT NULL DEFAULT 0` | Tổng lượt xem trong ngày |
| `watch_time_seconds` | `BIGINT` | `NOT NULL DEFAULT 0` | Tổng thời gian xem |
| `likes_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Lượt thích mới |
| `comments_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Bình luận mới |
| `shares_count` | `INTEGER` | `NOT NULL DEFAULT 0` | Chia sẻ mới |
| `new_followers` | `INTEGER` | `NOT NULL DEFAULT 0` | Follower tăng ròng |
| `estimated_revenue_cents` | `BIGINT` | `NOT NULL DEFAULT 0` | Doanh thu ước tính (đơn vị nhỏ nhất) |

- **Indexes:** PK trên `(creator_id, stat_date)`.

#### Bảng 33: `creator_wallets` & Bảng 34: `wallet_ledger_entries`
- **Mục đích:** Quản lý ví Creator và sổ cái giao dịch bất biến (quà tặng ảo, hội viên, doanh thu quảng cáo, rút tiền).
- **Primary Key:** `creator_wallets.user_id`, `wallet_ledger_entries.id`.
- **Foreign Keys:** `creator_wallets.user_id` -> `users(id) ON DELETE RESTRICT`, `wallet_ledger_entries.wallet_user_id` -> `creator_wallets(user_id) ON DELETE RESTRICT`.

| Bảng | Các trường chính | Mô tả |
| :--- | :--- | :--- |
| `creator_wallets` | `user_id (UUID PK, FK)`, `currency (CHAR(3) DEFAULT 'VND')`, `available_balance (BIGINT DEFAULT 0)`, `pending_balance (BIGINT DEFAULT 0)`, `monetization_tier (VARCHAR)`, `updated_at` | Dùng `BIGINT` lưu số tiền ở đơn vị nhỏ nhất (VND hoặc cents) — tuyệt đối không dùng `FLOAT`. |
| `wallet_ledger_entries` | `id (UUID PK)`, `wallet_user_id (FK)`, `entry_type (GIFT_IN/SUBSCRIPTION_IN/AD_SHARE/PAYOUT_OUT/REFUND)`, `amount (BIGINT)`, `balance_after (BIGINT)`, `reference_id (UUID)`, `idempotency_key (VARCHAR UNIQUE)`, `created_at` | Chỉ ghi thêm (Append-only), chống ghi trùng bằng `idempotency_key`. |

#### Bảng 35: `creator_subscriptions`
- **Mục đích:** Quản lý gói đăng ký hội viên trả phí của người hâm mộ với Creator.
- **Primary Key:** `id`
- **Foreign Keys:** `subscriber_id` -> `users(id)`, `creator_id` -> `users(id)`.

| Trường | Kiểu dữ liệu | Mô tả |
| :--- | :--- | :--- |
| `id`, `subscriber_id`, `creator_id`, `tier_name`, `price_amount (BIGINT)`, `status (ACTIVE/CANCELED/EXPIRED)`, `current_period_end (TIMESTAMPTZ)`, `created_at` | Quản lý quyền truy cập nội dung dành riêng cho hội viên. |

#### Bảng 36: `commerce_products` & Bảng 37: `post_product_tags` *(Future Social Commerce Hook)*
- **Mục đích:** Chuẩn bị cấu trúc để gắn thẻ sản phẩm trực tiếp trên video ngắn/ảnh mà không cần sửa cấu trúc bảng `posts`.
- **Primary Key:** `commerce_products.id`, `post_product_tags(post_id, product_id)`.
- **Foreign Keys:** `commerce_products.seller_id` -> `users(id)`, `post_product_tags.post_id` -> `posts(id) ON DELETE CASCADE`, `post_product_tags.product_id` -> `commerce_products(id) ON DELETE CASCADE`.

| Bảng | Các trường chính | Mô tả |
| :--- | :--- | :--- |
| `commerce_products` | `id (UUID PK)`, `seller_id (FK)`, `title`, `price_amount (BIGINT)`, `currency`, `thumbnail_url`, `external_or_shop_url`, `status (DRAFT/ACTIVE/ARCHIVED)`, `created_at` | Danh mục sản phẩm của Creator/Merchant. |
| `post_product_tags` | `post_id (PK, FK)`, `product_id (PK, FK)`, `timestamp_ms (INT NULL)`, `pos_x (REAL NULL)`, `pos_y (REAL NULL)` | Vị trí và mốc thời gian thẻ sản phẩm xuất hiện trên video/ảnh. |

---

### 2.7. Phân hệ Quản trị, Kiểm duyệt & Cấu hình (`admin_panel`)

#### Bảng 38: `content_reports`
- **Mục đích:** Hàng đợi báo cáo vi phạm từ người dùng hoặc tự động gắn cờ bởi Moderation Agent.
- **Primary Key:** `id`
- **Foreign Keys:** `reporter_id` -> `users(id) ON DELETE SET NULL`, `assigned_moderator_id` -> `users(id) ON DELETE SET NULL`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID báo cáo |
| `reporter_id` | `UUID` | `FK NULL` | Người báo cáo (`NULL` nếu AI Moderation tự gắn cờ) |
| `source` | `VARCHAR(20)` | `NOT NULL` | `USER_REPORT`, `AI_MODERATION` |
| `target_type` | `VARCHAR(20)` | `NOT NULL` | `USER`, `POST`, `COMMENT`, `MESSAGE` |
| `target_id` | `UUID` | `NOT NULL` | ID đối tượng bị báo cáo |
| `reason_code` | `VARCHAR(40)` | `NOT NULL` | `SPAM`, `HARASSMENT`, `NSFW`, `VIOLENCE`, `SCAM`, `COPYRIGHT` |
| `description` | `TEXT` | `NULL` | Mô tả chi tiết |
| `ai_confidence` | `REAL` | `NULL` | Độ tin cậy nếu do AI gắn cờ |
| `status` | `VARCHAR(20)` | `NOT NULL DEFAULT 'OPEN'` | `OPEN`, `IN_REVIEW`, `RESOLVED_ACTIONED`, `DISMISSED` |
| `assigned_moderator_id` | `UUID` | `FK NULL` | Kiểm duyệt viên phụ trách |
| `resolution_note` | `TEXT` | `NULL` | Ghi chú kết luận |
| `resolved_at` | `TIMESTAMPTZ` | `NULL` | Thời điểm xử lý |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm tạo |

- **Indexes:** `idx_reports_queue` (`status`, `created_at ASC`), `idx_reports_target` (`target_type`, `target_id`).

#### Bảng 39: `system_configs`
- **Mục đích:** Cấu hình động không cần deploy (giới hạn upload, feature flags, kill-switch AI).
- **Primary Key:** `config_key`
- **Foreign Keys:** `updated_by` -> `users(id) ON DELETE SET NULL`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `config_key` | `VARCHAR(100)` | `PK` | Khóa cấu hình (vd: `media.video.max_size_mb`) |
| `config_value_json` | `JSONB` | `NOT NULL` | Giá trị JSON (vd: `{"value": 250}`) |
| `description` | `TEXT` | `NOT NULL` | Mô tả tác dụng |
| `updated_by` | `UUID` | `FK NULL` | Admin cập nhật gần nhất |
| `updated_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm cập nhật |

- **Indexes:** PK trên `config_key`.

#### Bảng 40: `audit_logs`
- **Mục đích:** Nhật ký hoạt động bất biến (Admin actions, Thay đổi cấu hình, Ban tài khoản, AI Kill-switch).
- **Primary Key:** `id`
- **Foreign Keys:** `actor_id` -> `users(id) ON DELETE SET NULL`.

| Trường | Kiểu dữ liệu | Ràng buộc / Mặc định | Mô tả |
| :--- | :--- | :--- | :--- |
| `id` | `UUID` | `PK` | ID nhật ký |
| `actor_id` | `UUID` | `FK NULL` | Admin/Moderator thực hiện |
| `action` | `VARCHAR(60)` | `NOT NULL` | `USER_BAN`, `POST_REMOVE`, `CONFIG_UPDATE`, `AI_TOGGLE` |
| `target_type` | `VARCHAR(30)` | `NOT NULL` | Loại đối tượng bị tác động |
| `target_id` | `VARCHAR(100)` | `NOT NULL` | ID đối tượng |
| `diff_json` | `JSONB` | `DEFAULT '{}'` | Giá trị trước & sau khi đổi |
| `reason` | `TEXT` | `NULL` | Lý do bắt buộc với thao tác nhạy cảm |
| `ip_address` | `INET` | `NULL` | IP thực hiện |
| `created_at` | `TIMESTAMPTZ` | `NOT NULL DEFAULT NOW()` | Thời điểm thực hiện |

- **Indexes:** `idx_audit_actor_time` (`actor_id`, `created_at DESC`), `idx_audit_target` (`target_type`, `target_id`).
