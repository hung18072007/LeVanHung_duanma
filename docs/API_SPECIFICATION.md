# API SPECIFICATION — VYRO SOCIAL ECOSYSTEM

**Base URL:** `https://api.vyro.social/api/v1`  
**WebSocket URL:** `wss://api.vyro.social/ws/v1`  
**Định dạng chuẩn:** `application/json; charset=utf-8` (hỗ trợ `text/event-stream` cho AI Streaming).

---

## 0. Quy ước Chung (Global Conventions)

### 0.1. Cấu trúc Phản hồi Chuẩn (Standard Envelope)
- **Thành công:**
```json
{
  "success": true,
  "data": { ... },
  "meta": {
    "request_id": "req_01J...",
    "next_cursor": "eyJjcmVhdGVkX2F0Ijoi...",
    "has_more": true
  }
}
```
- **Lỗi (RFC 7807 style):**
```json
{
  "success": false,
  "error": {
    "code": "MEDIA_DURATION_EXCEEDED",
    "message": "Thời lượng video vượt quá giới hạn 180 giây.",
    "details": { "max_seconds": 180, "actual_seconds": 215 }
  },
  "meta": { "request_id": "req_01J..." }
}
```

### 0.2. Xác thực & Phân trang
- **Authentication:** `Authorization: Bearer <access_token>` (JWT RS256/EdDSA, TTL 15 phút). Refresh Token lưu trong `HttpOnly; Secure; SameSite=Lax` Cookie (Web PWA) hoặc Secure Storage (Mobile).
- **Pagination:** Dùng **Cursor-based Pagination** (`?cursor=...&limit=20`) cho Feed, Comments, Messages để tránh lệch dữ liệu khi có bài mới và giữ độ trễ O(1) ở trang sâu. Admin tables hỗ trợ thêm Offset Pagination.
- **Idempotency:** Các API tạo bài đăng, gửi tin nhắn, giao dịch ví hỗ trợ header `Idempotency-Key: <uuid>`.

---

## 1. Module Người dùng & Định danh (`users_auth`)

### 1.1. `POST /auth/register`
- **Mục đích:** Đăng ký tài khoản mới bằng Email/Password và gửi email xác thực.
- **Request Body:** `{ "email": "user@example.com", "username": "vyro_creator", "display_name": "Minh Anh", "password": "StrongPass#2026" }`
- **Response (`201 Created`):** `{ "user_id": "uuid", "email": "...", "status": "PENDING_VERIFY", "verification_sent": true }`
- **Authentication:** Public.
- **Authorization:** Guest (rate limit theo IP: 5 req/15 phút).
- **Validation:** `email` hợp lệ; `username` 3–30 ký tự `[a-z0-9_.]`, không chứa từ khóa cấm (`admin`, `vyro`, `support`); `password` ≥ 8 ký tự gồm chữ hoa, chữ thường, số.
- **Errors:** `409 EMAIL_ALREADY_EXISTS`, `409 USERNAME_TAKEN`, `422 VALIDATION_ERROR`, `429 RATE_LIMITED`.

### 1.2. `POST /auth/verify-email`
- **Mục đích:** Xác thực email qua token/OTP từ hộp thư.
- **Request Body:** `{ "email": "user@example.com", "token": "849201" }`
- **Response (`200 OK`):** `{ "verified": true, "access_token": "...", "expires_in": 900, "user": { ... } }` (+ Set Refresh Cookie).
- **Authentication / Authorization:** Public.
- **Validation:** Token đúng SHA-256 hash, chưa dùng (`consumed_at IS NULL`), còn hạn 15 phút.
- **Errors:** `400 TOKEN_INVALID_OR_EXPIRED`, `429 TOO_MANY_ATTEMPTS`.

### 1.3. `POST /auth/login`
- **Mục đích:** Đăng nhập bằng email hoặc `@username` + mật khẩu.
- **Request Body:** `{ "identifier": "vyro_creator", "password": "..." }`
- **Response (`200 OK`):** `{ "access_token": "...", "expires_in": 900, "user": { "id", "username", "display_name", "role", "avatar_url" } }`.
- **Authentication / Authorization:** Public. (Rate limit: 10 lần sai/IP/15p và 5 lần sai/account -> khóa tạm 15p).
- **Validation:** Identifier không rỗng; mật khẩu khớp Argon2id. Nếu tài khoản đang `DEACTIVATED` -> tự động kích hoạt lại hoặc trả cờ xác nhận.
- **Errors:** `401 INVALID_CREDENTIALS`, `403 EMAIL_NOT_VERIFIED`, `403 ACCOUNT_SUSPENDED`, `403 ACCOUNT_BANNED`, `429 RATE_LIMITED`.

### 1.4. `POST /auth/refresh` & `POST /auth/logout`
- **Mục đích:** `refresh` cấp cặp Access + Refresh Token mới (Rotation); `logout` thu hồi phiên hiện tại (hoặc `?all_devices=true`).
- **Request:** Refresh token đọc từ `HttpOnly` cookie hoặc body `{ "refresh_token": "..." }` (cho native client).
- **Response (`200 OK`):** `refresh` trả Access Token mới; `logout` trả `{ "revoked": true }`.
- **Authentication:** `refresh` dùng Refresh Token; `logout` dùng Bearer Access Token.
- **Validation:** Phát hiện tái sử dụng Refresh Token cũ (`token_family_id` reuse) -> lập tức thu hồi toàn bộ family phiên và báo lỗi `401 TOKEN_REUSE_DETECTED`.
- **Errors:** `401 INVALID_REFRESH_TOKEN`, `401 TOKEN_REUSE_DETECTED`.

### 1.5. `POST /auth/forgot-password` & `POST /auth/reset-password`
- **Mục đích:** Gửi link/OTP đặt lại mật khẩu và xác nhận mật khẩu mới.
- **Request:** `forgot-password`: `{ "email": "..." }`. `reset-password`: `{ "token": "...", "new_password": "..." }`.
- **Response (`200 OK`):** `forgot-password` luôn trả `{ "message": "Nếu email tồn tại, hướng dẫn đã được gửi." }` (chống User Enumeration). `reset-password` thu hồi toàn bộ `auth_sessions` cũ.
- **Authentication / Authorization:** Public.
- **Validation:** Mật khẩu mới đạt chuẩn độ mạnh, khác mật khẩu cũ; token dùng 1 lần trong 15 phút.
- **Errors:** `400 TOKEN_INVALID_OR_EXPIRED`, `422 WEAK_PASSWORD`, `429 RATE_LIMITED`.

### 1.6. `GET /auth/oauth/google/url` & `POST /auth/oauth/google/callback`
- **Mục đích:** Khởi tạo luồng Google OAuth 2.0 (PKCE + `state`) và đổi `code` lấy token đăng nhập VYRO.
- **Request (`callback`):** `{ "code": "...", "state": "...", "code_verifier": "..." }`
- **Response (`200 OK`):** `{ "access_token": "...", "is_new_user": true, "needs_username_setup": true, "user": { ... } }`
- **Authentication / Authorization:** Public.
- **Validation:** Verify `state` từ Redis (chống CSRF) và ID Token signature/audience từ Google.
- **Errors:** `400 INVALID_OAUTH_STATE`, `401 OAUTH_EXCHANGE_FAILED`, `403 ACCOUNT_BANNED`.

### 1.7. `POST /auth/ws-ticket`
- **Mục đích:** Cấp vé kết nối WebSocket dùng 1 lần (hết hạn 30 giây) để không phải truyền JWT trên query URL.
- **Request:** Empty body.
- **Response (`200 OK`):** `{ "ticket": "wst_9f8a...", "expires_in": 30 }`
- **Authentication:** Bearer Access Token.
- **Authorization:** User `ACTIVE`.
- **Errors:** `401 UNAUTHORIZED`.

### 1.8. `GET /users/{username}` & `PATCH /users/me/profile`
- **Mục đích:** Xem hồ sơ công khai người dùng và cập nhật hồ sơ cá nhân (tên, bio, website, `avatar_media_id`, `cover_media_id`).
- **Request (`PATCH`):** `{ "display_name": "...", "bio": "...", "website_url": "...", "avatar_media_id": "uuid", "cover_media_id": "uuid" }`
- **Response (`200 OK`):** Thông tin Profile, bộ đếm (`followers_count`, `following_count`, `posts_count`), quan hệ với người xem (`is_following`, `is_followed_by`, `is_blocked`).
- **Authentication:** `GET` Optional (ẩn nếu bị block); `PATCH` Required.
- **Authorization:** Chỉ chủ tài khoản sửa được profile mình; media gắn vào avatar/cover phải thuộc `owner_id == current_user.id` và trạng thái `READY`.
- **Validation:** `display_name` 1–60 ký tự, `bio` ≤ 160 ký tự, `website_url` chỉ cho phép `http://` hoặc `https://`.
- **Errors:** `404 USER_NOT_FOUND`, `403 USER_BLOCKED`, `400 MEDIA_NOT_READY`.

### 1.9. `POST /users/{user_id}/follow` & `DELETE /users/{user_id}/follow`
- **Mục đích:** Theo dõi hoặc hủy theo dõi người dùng. (Với tài khoản riêng tư: `POST /users/me/follow-requests/{follower_id}/approve` hoặc `reject`).
- **Response (`200 OK`):** `{ "following_status": "ACCEPTED" | "PENDING" | "NONE", "followers_count": 1204 }`
- **Authentication:** Required.
- **Authorization:** Không thể tự follow mình; không thể follow nếu có quan hệ Block 2 chiều.
- **Errors:** `400 CANNOT_FOLLOW_SELF`, `403 BLOCKED_RELATION`, `404 USER_NOT_FOUND`.

### 1.10. `POST /users/{user_id}/block`, `DELETE /users/{user_id}/block` & `POST /users/{user_id}/report`
- **Mục đích:** Chặn/bỏ chặn người dùng và gửi báo cáo vi phạm (`reason_code`, `description`).
- **Request (`report`):** `{ "reason_code": "HARASSMENT", "description": "Gửi tin nhắn đe dọa" }`
- **Response (`200 OK` / `201 Created`):** `{ "blocked": true }` hoặc `{ "report_id": "uuid", "status": "OPEN" }`.
- **Authentication:** Required.
- **Authorization:** User `ACTIVE`. Khi chặn, hệ thống tự động hủy `user_follows` cả 2 chiều.
- **Errors:** `400 CANNOT_BLOCK_SELF`, `409 ALREADY_REPORTED_RECENTLY`.

### 1.11. `GET /users/me/privacy`, `PATCH /users/me/privacy`, `POST /users/me/deactivate`, `POST /users/me/delete-request`
- **Mục đích:** Quản lý cài đặt quyền riêng tư, vô hiệu hóa tạm thời hoặc yêu cầu xóa vĩnh viễn tài khoản (yêu cầu nhập lại mật khẩu hoặc xác nhận re-auth token).
- **Request (`delete-request`):** `{ "password": "...", "reason": "Không còn nhu cầu sử dụng" }`
- **Response (`200 OK`):** `{ "status": "DEACTIVATED" }` hoặc `{ "deletion_scheduled_at": "2026-12-31T00:00:00Z" }`.
- **Authentication & Authorization:** Required + Re-authentication cho thao tác xóa tài khoản.
- **Errors:** `401 INVALID_PASSWORD`, `422 INVALID_ENUM_VALUE`.

---

## 2. Module Upload Media & Xử lý Video (`media_pipeline`)

### 2.1. `GET /media/config`
- **Mục đích:** Trả về giới hạn upload hiện tại (đọc từ `system_configs` + Redis cache) để UI hiển thị và kiểm tra trước khi chọn file.
- **Response (`200 OK`):**
```json
{
  "video": { "max_size_mb": 250, "max_duration_sec": 180, "max_height": 1080, "allowed_mimes": ["video/mp4", "video/quicktime", "video/webm"] },
  "image": { "max_size_mb": 20, "max_per_post": 10, "allowed_mimes": ["image/jpeg", "image/png", "image/webp"] },
  "chunk_size_bytes": 5242880
}
```
- **Authentication:** Required.

### 2.2. `POST /media/uploads/init`
- **Mục đích:** Khởi tạo phiên Chunk/Multipart Upload (hoặc Single Presigned PUT nếu file ≤ 5MB).
- **Request Body:** `{ "media_kind": "VIDEO", "filename": "clip.mp4", "declared_mime": "video/mp4", "size_bytes": 104857600, "sha256_hash": "e3b0c44..." }`
- **Response (`201 Created`):**
```json
{
  "media_id": "uuid",
  "chunk_size_bytes": 5242880,
  "total_parts": 20,
  "upload_urls": [
    { "part_number": 1, "url": "https://r2-quarantine.../part1?X-Amz-Signature=...", "expires_in": 3600 }
  ]
}
```
- **Authentication:** Required.
- **Authorization:** Kiểm tra quota upload theo ngày của user và rate limit chống spam upload.
- **Validation:** `size_bytes <= config.max_size_bytes`; `declared_mime` nằm trong whitelist; `filename` sanitize path traversal.
- **Errors:** `413 FILE_TOO_LARGE`, `415 UNSUPPORTED_MEDIA_TYPE`, `429 UPLOAD_QUOTA_EXCEEDED`.

### 2.3. `GET /media/uploads/{media_id}/resume`
- **Mục đích:** Hỗ trợ Resume Upload khi rớt mạng: trả về danh sách `part_number` đã upload thành công và cấp lại Presigned URL mới cho các part còn thiếu.
- **Response (`200 OK`):** `{ "media_id": "uuid", "status": "UPLOADING", "uploaded_parts": [1, 2, 3], "missing_part_urls": [ ... ] }`
- **Authentication / Authorization:** Required; `media.owner_id == current_user.id`.
- **Errors:** `404 UPLOAD_SESSION_NOT_FOUND`, `410 UPLOAD_SESSION_EXPIRED`.

### 2.4. `POST /media/uploads/{media_id}/complete`
- **Mục đích:** Xác nhận hoàn tất tất cả chunk, ghép file trên S3/R2 Quarantine và đẩy job vào Redis Queue cho FFmpeg Worker.
- **Request Body:** `{ "parts": [{ "part_number": 1, "etag": "\"abc...\"" }, ...] }`
- **Response (`202 Accepted`):** `{ "media_id": "uuid", "status": "QUEUED", "poll_url": "/api/v1/media/uuid/status" }`
- **Authentication / Authorization:** Required; `media.owner_id == current_user.id`.
- **Validation:** Đủ số part khớp tổng dung lượng khai báo.
- **Errors:** `400 INCOMPLETE_PARTS`, `409 ALREADY_COMPLETED`.

### 2.5. `GET /media/{media_id}/status` & `DELETE /media/{media_id}`
- **Mục đích:** Kiểm tra tiến độ xử lý (`QUEUED`, `PROCESSING`, `READY`, `FAILED`) kèm CDN URL khi sẵn sàng; hoặc hủy/xóa media chưa gắn vào bài đăng.
- **Response (`200 OK`):** `{ "media_id": "uuid", "status": "READY", "progress_pct": 100, "hls_manifest_url": "https://cdn.vyro.social/.../master.m3u8", "mp4_fallback_url": "...", "thumbnail_url": "...", "duration_ms": 42000, "width": 1080, "height": 1920 }`
- **Authentication / Authorization:** Required; chỉ chủ sở hữu xem trạng thái chi tiết khi chưa `READY`.
- **Errors:** `404 MEDIA_NOT_FOUND`, `409 MEDIA_IN_USE` (nếu cố xóa media đang gắn vào bài đã đăng).

---

## 3. Module Camera & Editors (`studio`)

### 3.1. `POST /studio/projects`, `GET /studio/projects`, `GET /studio/projects/{id}`, `PATCH /studio/projects/{id}`, `DELETE /studio/projects/{id}`
- **Mục đích:** Lưu, tải và cập nhật bản nháp Camera, Photo Editor hoặc Video Editor (lưu Project Graph JSON đa lớp).
- **Request (`POST/PATCH`):** `{ "project_type": "VIDEO", "title": "Vlog Đà Lạt", "aspect_ratio": "9:16", "template_id": null, "timeline_json": { "tracks": [...], "filters": {...} } }`
- **Response (`200 OK` / `201 Created`):** Bản ghi `editor_projects` đầy đủ.
- **Authentication / Authorization:** Required; `project.user_id == current_user.id`.
- **Validation:** `timeline_json` khớp Pydantic schema (kiểm tra tổng duration ≤ 180s, số lượng clip/layer hợp lệ, mọi `source_media_id` thuộc quyền user).
- **Errors:** `400 INVALID_TIMELINE_GRAPH`, `403 FORBIDDEN_MEDIA_REF`, `404 PROJECT_NOT_FOUND`.

### 3.2. `GET /studio/templates`
- **Mục đích:** Lấy danh sách mẫu video dựng sẵn (Templates) cho Video Editor.
- **Query:** `?category=vlog&cursor=...&limit=20`
- **Response (`200 OK`):** Danh sách template kèm `preview_url`, `slot_count`, `duration_ms`, `template_graph_json`.
- **Authentication:** Optional.

### 3.3. `POST /studio/projects/{id}/render`
- **Mục đích:** Gửi yêu cầu Server FFmpeg Worker render Video Editor project phức tạp (nhiều lớp/template/phụ đề) thành 1 `media_asset` hoàn chỉnh.
- **Response (`202 Accepted`):** `{ "project_id": "uuid", "render_status": "RENDERING", "output_media_id": "uuid" }`
- **Authentication / Authorization:** Required; chỉ chủ project; rate limit chống spam CPU render (ví dụ tối đa 10 server-renders/giờ ở gói Free).
- **Errors:** `409 RENDER_ALREADY_IN_PROGRESS`, `429 RENDER_QUOTA_EXCEEDED`.

---

## 4. Module Social Feed & Khám phá (`social_feed`)

### 4.1. `GET /feed/for-you` & `GET /feed/following`
- **Mục đích:** Lấy danh sách bài đăng (Video/Ảnh/Văn bản) cho tab **Dành cho bạn** và **Đang theo dõi**.
- **Query:** `?cursor=...&limit=15&post_type=ALL|VIDEO`
- **Response (`200 OK`):** Danh sách bài viết kèm thông tin tác giả rút gọn, danh sách `media` (HLS/WebP URL), bộ đếm tương tác, cờ `is_liked`, `is_bookmarked`, `is_following_author`.
- **Authentication:** `for-you` Optional (nếu chưa đăng nhập dùng Global Trending + anon session); `following` Required.
- **Authorization:** Tự động loại bỏ bài của user bị block, user bị suspended, và bài `PRIVATE` / `FOLLOWERS` không đủ quyền xem.
- **Errors:** `401 UNAUTHORIZED` (cho `/feed/following`), `400 INVALID_CURSOR`.

### 4.2. `POST /posts`, `GET /posts/{post_id}`, `DELETE /posts/{post_id}`
- **Mục đích:** Xuất bản bài đăng mới (Video, 1–10 Ảnh, hoặc Văn bản), xem chi tiết bài đăng, hoặc xóa mềm bài đăng.
- **Request (`POST /posts`):**
```json
{
  "post_type": "IMAGE",
  "caption": "Sáng cuối tuần #vyro #coffee @minhanh",
  "visibility": "PUBLIC",
  "allow_comments": true,
  "media_items": [
    { "media_id": "uuid-1", "sort_order": 0, "alt_text": "Cà phê sáng" }
  ]
}
```
- **Response (`201 Created`):** Object bài đăng hoàn chỉnh.
- **Authentication / Authorization:** Required; `DELETE` chỉ tác giả hoặc Moderator/Admin.
- **Validation:** `VIDEO` bắt buộc đúng 1 media loại `VIDEO` trạng thái `READY`; `IMAGE` 1–10 media loại `IMAGE` trạng thái `READY`; `TEXT` không cần media nhưng `caption` không rỗng (1–2200 ký tự).
- **Errors:** `400 MEDIA_NOT_READY`, `422 MEDIA_LIMIT_EXCEEDED`, `403 NOT_POST_OWNER`, `404 POST_NOT_FOUND`.

### 4.3. `POST /posts/{post_id}/like`, `DELETE /posts/{post_id}/like`, `POST /posts/{post_id}/bookmark`, `DELETE /posts/{post_id}/bookmark`, `POST /posts/{post_id}/share`
- **Mục đích:** Thích/Bỏ thích, Lưu/Bỏ lưu và ghi nhận lượt Chia sẻ bài đăng (idempotent).
- **Response (`200 OK`):** `{ "liked": true, "likes_count": 342 }` (tương tự cho bookmark/share).
- **Authentication:** Required (`share` có thể cho phép guest ghi nhận lượt share link).
- **Authorization:** Không tương tác được với bài của user đã chặn mình.
- **Errors:** `404 POST_NOT_FOUND`, `403 ACCESS_DENIED`.

### 4.4. `GET /posts/{post_id}/comments`, `POST /posts/{post_id}/comments`, `DELETE /comments/{comment_id}`, `POST /comments/{comment_id}/like`
- **Mục đích:** Đọc danh sách bình luận gốc (hoặc replies qua `?parent_id=uuid`), tạo bình luận/trả lời 2 cấp, xóa hoặc thích bình luận.
- **Request (`POST`):** `{ "content": "Video quay đẹp quá!", "parent_comment_id": null }`
- **Response (`201 Created`):** Object bình luận kèm thông tin tác giả.
- **Authentication / Authorization:** `GET` Optional; `POST/DELETE/LIKE` Required. Kiểm tra `post.allow_comments == true` và `user_privacy_settings.who_can_comment`.
- **Validation:** `content` 1–1000 ký tự; nếu `parent_comment_id` đã là reply (có cha), tự động gắn vào `parent_comment_id` gốc (giữ cây phẳng 2 cấp).
- **Errors:** `403 COMMENTS_DISABLED`, `404 POST_NOT_FOUND`.

### 4.5. `GET /search` & `GET /hashtags/{tag}/posts`
- **Mục đích:** Tìm kiếm đa thực thể (`?q=keyword&type=all|users|posts|hashtags&cursor=...`) và xem danh sách bài theo `#hashtag` (`?sort=top|recent`).
- **Response (`200 OK`):** Kết quả phân nhóm hoặc danh sách theo loại.
- **Authentication:** Optional.
- **Validation:** `q` tối thiểu 1 ký tự, tối đa 100 ký tự (sanitize ký tự đặc biệt trước khi đưa vào `tsvector`).
- **Errors:** `400 QUERY_TOO_SHORT`.

### 4.6. `POST /feed/watch-events` & `GET /users/me/watch-history`
- **Mục đích:** Gửi batch sự kiện xem video (`post_id`, `watch_duration_ms`, `completion_rate`, `source_feed`) và xem lại Lịch sử xem cá nhân (`DELETE /users/me/watch-history` để xóa lịch sử).
- **Request (`POST`):** `{ "events": [{ "post_id": "uuid", "watch_duration_ms": 14500, "video_duration_ms": 15000, "source_feed": "FOR_YOU" }] }`
- **Response (`202 Accepted`):** `{ "accepted": 1 }`
- **Authentication:** `POST` Optional (dùng `anon_id` nếu guest); `GET/DELETE` Required.

---

## 5. Module AI Chatbot & Hệ thống AI Agent (`ai_studio`)

### 5.1. `POST /ai/threads`, `GET /ai/threads`, `GET /ai/threads/{thread_id}/messages`, `DELETE /ai/threads/{thread_id}`
- **Mục đích:** Tạo, liệt kê, đọc lịch sử và xóa phiên trò chuyện AI (Chatbot hoặc Studio Agent).
- **Request (`POST`):** `{ "agent_type": "CHATBOT", "title": "Ý tưởng video tháng 12", "context_post_id": null }`
- **Response (`201 Created`):** `{ "thread_id": "uuid", "agent_type": "CHATBOT", "memory_enabled": true }`
- **Authentication / Authorization:** Required; chỉ chủ sở hữu `thread.user_id == current_user.id`.

### 5.2. `POST /ai/threads/{thread_id}/chat` (Hỗ trợ SSE Streaming)
- **Mục đích:** Gửi tin nhắn cho AI Chatbot (hỏi đáp, hướng dẫn app RAG, viết caption, gợi ý hashtag, gợi ý ý tưởng, phân tích nội dung).
- **Request Body:** `{ "message": "Viết 3 caption hài hước cho video review quán cà phê", "stream": true, "attachments": [] }`
- **Response (`200 OK` - `text/event-stream` hoặc JSON):** Stream từng chunk text + metadata cuối (`tokens_used`, `structured_suggestions`).
- **Authentication / Authorization:** Required; kiểm tra quota AI theo ngày.
- **Validation:** `message` 1–4000 ký tự; chạy qua Input Guardrail & PII Scrubber trước khi gửi LLM.
- **Errors:** `429 AI_QUOTA_EXCEEDED`, `503 AI_PROVIDER_UNAVAILABLE`.

### 5.3. `POST /ai/agents/{agent_name}/invoke`
- **Mục đích:** Gọi trực tiếp một trong 8 Agent chuyên biệt (`content`, `video`, `caption`, `hashtag`, `creator`, `analytics`, `support`, `moderation`).
- **Request Body:**
```json
{
  "thread_id": "uuid-optional",
  "goal": "Lên kế hoạch đăng bài 7 ngày tới dựa trên hiệu suất tháng qua và chuẩn bị sẵn 1 bài nháp",
  "context": { "post_id": "uuid-optional", "niche": "tech_review" }
}
```
- **Response (`200 OK`):**
```json
{
  "thread_id": "uuid",
  "agent_name": "creator",
  "reply": "Dựa trên phân tích 30 ngày qua, khung giờ 20:00 có lượt xem cao nhất...",
  "structured_output": { "schedule": [...] },
  "pending_actions": [
    {
      "action_id": "uuid-action",
      "action_type": "SCHEDULE_POST",
      "summary_text": "Lên lịch đăng bài 'Top 3 mẹo quay video' vào 20:00 ngày mai",
      "expires_at": "2026-12-01T08:15:00Z"
    }
  ]
}
```
- **Authentication / Authorization:** Required. `moderation` agent chỉ Admin/Moderator hoặc hệ thống gọi nội bộ; các agent còn lại kiểm tra `user_id` scoping trên mọi Tool call.
- **Errors:** `403 AGENT_NOT_ALLOWED`, `429 AI_QUOTA_EXCEEDED`.

### 5.4. `POST /ai/actions/{action_id}/confirm` & `POST /ai/actions/{action_id}/reject`
- **Mục đích:** Cổng xác nhận **Human-in-the-Loop (HITL)** để thực thi hoặc hủy bỏ hành động quan trọng do AI Agent đề xuất (đăng bài, xóa bài, gửi tin nhắn).
- **Request (`confirm`):** `{ "edited_payload": null }` (cho phép user chỉnh nhẹ caption trước khi xác nhận nếu muốn).
- **Response (`200 OK`):** `{ "action_id": "uuid", "status": "EXECUTED", "result": { "post_id": "uuid" } }`
- **Authentication / Authorization:** Required; `pending_action.user_id == current_user.id`; hành động chỉ thực thi 1 lần (`status == AWAITING_CONFIRMATION` và chưa quá `expires_at`).
- **Errors:** `404 ACTION_NOT_FOUND`, `409 ACTION_ALREADY_RESOLVED`, `410 ACTION_EXPIRED`.

---

## 6. Module Nhắn tin & Thông báo (`messaging`, `notifications`)

### 6.1. `POST /conversations`, `GET /conversations`, `PATCH /conversations/{id}`
- **Mục đích:** Tạo hoặc lấy phòng chat 1-1 (idempotent theo `direct_pair_key`) / tạo nhóm chat mới; liệt kê hộp thư đến; đổi tên/thành viên nhóm.
- **Request (`POST`):** `{ "conv_type": "DIRECT", "participant_ids": ["uuid-2"], "title": null }`
- **Response (`200 OK` / `201 Created`):** Object hội thoại + danh sách thành viên + `unread_count`.
- **Authentication / Authorization:** Required; kiểm tra `user_blocks` và `user_privacy_settings.who_can_message`.
- **Errors:** `403 MESSAGING_PRIVACY_RESTRICTED`, `403 USER_BLOCKED`, `422 GROUP_SIZE_EXCEEDED`.

### 6.2. `GET /conversations/{id}/messages`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/read`
- **Mục đích:** Tải lịch sử tin nhắn (cursor), gửi tin nhắn mới (Văn bản, Ảnh, Video, File, Share Post), và đánh dấu đã xem (`last_read_message_id`).
- **Request (`POST messages`):**
```json
{
  "client_msg_id": "uuid",
  "message_type": "MEDIA",
  "body": "Gửi bạn bản cut mới nhất",
  "attachment_media_ids": ["uuid-media"],
  "reply_to_message_id": null
}
```
- **Response (`201 Created`):** Tin nhắn đã lưu DB (đồng thời Server phát qua Redis Pub/Sub tới WebSocket của các thành viên khác).
- **Authentication / Authorization:** Required; người gửi phải là thành viên đang hoạt động trong hội thoại (`left_at IS NULL`).

### 6.3. Giao thức WebSocket (`/ws/v1?ticket=wst_...`)
- **Sự kiện Client -> Server:**
  - `ping` -> trả `pong` + gia hạn `presence:user:{id}` (TTL 60s).
  - `typing.start` / `typing.stop` (`{ "conversation_id": "uuid" }`).
  - `message.read` (`{ "conversation_id": "uuid", "message_id": "uuid" }`).
- **Sự kiện Server -> Client:**
  - `message.new` (tin nhắn mới trong hội thoại).
  - `message.read_receipt` (ai đã xem tới tin nhắn nào).
  - `presence.update` (`user_id`, `is_online`, `last_seen_at`).
  - `media.status` (`media_id`, `status: READY|FAILED`, CDN URLs).
  - `notification.new` (thông báo tương tác mới).

### 6.4. `GET /notifications` & `POST /notifications/mark-read`
- **Mục đích:** Lấy danh sách thông báo và số lượng chưa đọc; đánh dấu đã đọc 1 hoặc tất cả thông báo.
- **Request (`mark-read`):** `{ "notification_ids": ["uuid-1"], "mark_all": false }`
- **Response (`200 OK`):** `{ "unread_count": 0 }`
- **Authentication:** Required.

---

## 7. Module Kinh tế Sáng tạo & Social Commerce Hooks (`creator_economy`)

### 7.1. `GET /creator/analytics/overview`
- **Mục đích:** Trả về số liệu tổng hợp cho Creator Dashboard (lượt xem, thời gian xem, tương tác, tăng trưởng follower, top bài viết).
- **Query:** `?range=7d|30d|90d`
- **Response (`200 OK`):** `{ "summary": { "views": 125400, "watch_hours": 840, "engagement_rate": 0.084, "new_followers": 1230 }, "daily_series": [...], "top_posts": [...] }`
- **Authentication / Authorization:** Required.

### 7.2. `GET /creator/wallet` & `GET /creator/wallet/ledger`
- **Mục đích:** Xem số dư khả dụng, số dư chờ đối soát, điều kiện bật kiếm tiền và lịch sử sổ cái giao dịch.
- **Authentication / Authorization:** Required; chủ ví.

### 7.3. `POST /creator/gifts/send` & `POST /creator/subscriptions` *(Phase 3+)*
- **Mục đích:** Gửi quà ảo hoặc đăng ký hội viên trả phí (bắt buộc `Idempotency-Key` và thực thi trong transaction khóa hàng `SELECT ... FOR UPDATE`).

### 7.4. `GET /commerce/products` & `POST /posts/{post_id}/product-tags` *(Future Social Commerce Hook)*
- **Mục đích:** Quản lý danh mục sản phẩm và gắn thẻ sản phẩm vào video/ảnh của Creator.

---

## 8. Module Quản trị Hệ thống (`admin_panel`)

*Toàn bộ endpoint `/admin/*` yêu cầu Bearer Token có `role IN ('MODERATOR', 'ADMIN', 'SUPER_ADMIN')` và ghi nhận `audit_logs` cho mọi thao tác thay đổi dữ liệu.*

| Method & Endpoint | Mục đích | Quyền tối thiểu | Validation / Ghi chú |
| :--- | :--- | :--- | :--- |
| `GET /admin/stats/overview` | Thống kê hệ thống (DAU/MAU, bài mới, queue depth, dung lượng R2, chi phí AI) | `MODERATOR` | Cache 60 giây |
| `GET /admin/users` & `PATCH /admin/users/{id}/status` | Tìm user, tạm khóa (`SUSPENDED`), cấm (`BANNED`), mở khóa, cấp tích xanh | `ADMIN` (`MODERATOR` chỉ suspend) | Bắt buộc có `reason` để lưu Audit Log |
| `GET /admin/reports` & `POST /admin/reports/{id}/resolve` | Xem hàng đợi báo cáo (User + AI Moderation) và ra quyết định (Dismiss / Remove Post / Warn / Ban) | `MODERATOR` | Cập nhật `status`, `resolution_note` |
| `DELETE /admin/posts/{id}` & `DELETE /admin/comments/{id}` | Gỡ bỏ nội dung vi phạm chính sách | `MODERATOR` | Bắt buộc `reason`, gửi thông báo cho tác giả |
| `GET /admin/ai/overview` & `PATCH /admin/ai/config` | Xem token usage/cost, bật/tắt từng AI Agent (Kill-switch), đổi model routing | `ADMIN` | Cập nhật `system_configs` + invalidate Redis |
| `GET /admin/storage/summary` & `POST /admin/storage/cleanup` | Thống kê dung lượng media, kích hoạt dọn dẹp file rác/quarantine quá hạn | `ADMIN` | Chạy job bất đồng bộ |
| `GET /admin/configs` & `PUT /admin/configs/{key}` | Đọc và cập nhật cấu hình hệ thống (giới hạn upload MB, duration, feature flags) | `SUPER_ADMIN` | Validate JSON schema của key |
| `GET /admin/audit-logs` | Tra cứu nhật ký hoạt động bất biến của đội ngũ quản trị | `ADMIN` | Hỗ trợ lọc theo `actor_id`, `action`, `date_range` |
