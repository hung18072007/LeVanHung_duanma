# VYRO SOCIAL ECOSYSTEM — PROMPT 11 AUDIT REPORT

**Ngày kiểm tra:** 2026-12-02  
**Nhánh Git:** `main` (commit `87e8026`, working tree sạch trước khi bắt đầu Prompt 11)  
**Mục tiêu:** Đánh giá hiện trạng thực tế (source code, DB schema, migrations, APIs, WebSocket, PWA Service Worker, Media Pipeline, Frontend UI, tests) trước khi triển khai **Hệ thống Nhắn tin & Thông báo Thời gian thực (Prompt 11)**.

---

## 1. Tóm tắt kiểm tra hiện trạng (Code-Verified Audit)

### 1.1. Infrastructure, Auth, Redis, Media & AI Agents
- **Auth & Privacy (`apps/api/src/modules/users_auth/`):** Hoàn thiện JWT Bearer access/refresh token, `AuthenticatedUser`, `UsersFacade` với `can_message_user`, `is_blocked_pair`, `get_author_summaries`, `get_show_online_map`, cấp ticket WS 1 lần `POST /api/v1/auth/ws-ticket`.
- **Redis & Event Bus (`apps/api/src/core_shared/`):** Có `redis_client.py` (kết nối Redis thật hoặc `None` fallback khi dev Windows local), `rate_limit.py` (sliding window Redis + local fallback), `event_bus.py` (`InProcessEventBus`), `ws_manager.py` (multi-connection per user tối đa 5 socket, Redis Pub/Sub `user:*` + local fallback).
- **Media Pipeline (`apps/api/src/modules/media_pipeline/`):**
  - Đã hỗ trợ `IMAGE`, `VIDEO`, `AVATAR`, `COVER`, `DOCUMENT` với quarantine bucket, magic-bytes detection (`detect_magic_mime`), malware scan hook (`scan_file_for_malware`), Pillow WebP resize/EXIF strip, FFmpeg/CDN delivery.
  - **Khoảng trống cho Prompt 11:** `UploadInitRequest` chưa cho phép `media_kind="AUDIO"` (tin nhắn thoại); `detect_magic_mime` chưa nhận diện `audio/webm`, `audio/ogg`, `audio/mpeg`, `audio/wav`, `audio/mp4`; nhánh `DOCUMENT` chưa kiểm tra allowlist MIME/extension an toàn & giới hạn dung lượng riêng; `MediaAsset(visibility="PRIVATE")` chưa hỗ trợ cấp quyền xem cho thành viên hội thoại (hiện chỉ `owner_id`).
- **AI Agents (`apps/api/src/modules/ai_agents/`):** Đã tích hợp `NotificationService.create_and_push` cho yêu cầu phê duyệt (`WAITING_APPROVAL`), cần bổ sung thông báo kết quả tác vụ hoàn tất/lỗi (`AI_AGENT_RESULT`) và liên kết chuẩn xác tới `/ai/agents?taskId=...`.

### 1.2. Messaging Core (`apps/api/src/modules/messaging/` + migration `0004_phase3_messaging_notif`)
- **Đã có (Baseline Prompt 03):**
  - Bảng DB: `conversations`, `conversation_members`, `messages`, `message_attachments`.
  - APIs: `POST /conversations`, `GET /conversations`, `PATCH /conversations/{id}`, `GET /conversations/{id}/messages`, `POST /conversations/{id}/messages`, `POST /conversations/{id}/read`, `POST /messages/{id}/report`.
  - Logic: Chat 1-1 (`direct_pair_key`), tạo nhóm, chống trùng `client_msg_id`, kiểm tra quyền riêng tư & chặn (`is_blocked_pair`).
  - Tests hiện có: `apps/api/tests/test_phase3_messaging.py` (1 test passed `0.92s`), `test_e2e_journey.py`.
- **Chưa có / Đang thiếu cho Prompt 11:**
  - **Bảng DB thiếu:** `message_reactions`, `message_read_receipts`, `message_pins`, `message_edits`, `user_presence`.
  - **Cột thiếu trên bảng hiện tại:**
    - `conversation_members`: thiếu `is_archived`, `archived_at`, `is_pinned`, `pinned_at`.
    - `messages`: thiếu `status` (`SENDING`/`SENT`/`DELIVERED`/`READ`/`FAILED`), `edited_at`, `unsent_at`, `forwarded_from_message_id`.
    - `message_attachments`: thiếu `mime_type`, `duration_ms`.
  - **Nghiệp vụ & API thiếu:**
    - `GET /conversations/{id}`, tìm kiếm cuộc trò chuyện (`?q=`), archive & pin cuộc trò chuyện, cập nhật ảnh nhóm, chuyển quyền `OWNER`, endpoint `POST /conversations/{id}/members` & `DELETE /conversations/{id}/members/{user_id}`.
    - Tin nhắn thoại (`VOICE`), phản hồi (`reply_to` hydrated), chuyển tiếp (`FORWARD`), thả cảm xúc (`POST/DELETE /messages/{id}/reactions`), sửa tin nhắn (`PATCH /messages/{id}` lưu `message_edits`), thu hồi (`POST /messages/{id}/unsend` hoặc mode thu hồi) & xóa (`DELETE /messages/{id}`), ghim/bỏ ghim (`POST/DELETE /messages/{id}/pin`), cursor pagination (`cursor` / `before_id`), tìm kiếm tin nhắn (`GET /conversations/{id}/messages/search`), đánh dấu đã nhận (`DELIVERED`) & đã đọc từng tin (`POST /messages/{id}/read`), đồng bộ multi-device, rate limit chống spam.

### 1.3. Real-time WebSocket (`apps/api/src/modules/messaging/ws_router.py`, `core_shared/ws_manager.py`, `apps/web/src/lib/ws-client.ts`)
- **Đã có:** Endpoint `/ws/v1?ticket=...`, `ping`/`pong`, `typing.start`/`typing.stop`, `message.new`, `message.read_receipt`, `notification.new`, client reconnect backoff cơ bản.
- **Chưa có / Lỗi thiết kế cần khắc phục:**
  1. `ws_router.py` chưa xác thực người gửi typing có phải thành viên hợp lệ đang hoạt động của `conversation_id` trước khi phát `typing` (rủi ro truy cập trái phép).
  2. Chưa hỗ trợ xác thực Access Token trực tiếp (header `Authorization: Bearer ...` / query / handshake frame) song song với cơ chế one-time `ticket`.
  3. Event payload chưa theo schema thống nhất (`event_id`, `event_type`, `conversation_id`, `sender_id`, `payload`, `created_at`) và chưa phát đủ 14 loại event (`message:new`, `message:updated`, `message:deleted`, `message:delivered`, `message:read`, `message:reaction`, `message:typing`, `conversation:created`, `conversation:updated`, `conversation:member_added`, `conversation:member_removed`, `user:online`, `user:offline`, `notification:new`).
  4. Chưa broadcast `user:online` / `user:offline` và chưa lưu `user_presence` khi đóng/mở kết nối cuối cùng.
  5. Client `ws-client.ts` chưa có bộ lọc chống duplicate theo `event_id` và chưa resync khi reconnect.

### 1.4. Notification Center & Web Push (`apps/api/src/modules/notifications/`, `apps/web/public/sw.js`)
- **Đã có:** Bảng `notifications`, API `GET /notifications`, `POST /notifications/mark-read`, handlers cho `user.followed`, `post.liked`, `post.commented`, `post.shared`, `media.ready`, cùng `manifest.webmanifest`, `sw.js` (chỉ cache shell) và `PwaRegistrar.tsx`.
- **Chưa có:**
  - Bảng `notification_preferences`, `notification_deliveries`, `device_subscriptions`.
  - API `GET /notifications/unread-count`, `POST /notifications/{id}/read`, `POST /notifications/read-all`, `DELETE /notifications/{id}`, cursor pagination, lọc đa loại, chống tạo thông báo trùng lặp.
  - Tự động phát hiện `@username` mention trong bình luận (`COMMENT_MENTION`), thông báo tin nhắn mới (`NEW_MESSAGE` tôn trọng mute & preferences), lời mời/thêm vào nhóm (`GROUP_INVITE`), kết quả/phê duyệt AI Agent (`AI_AGENT_*`), cảnh báo bảo mật tài khoản (`ACCOUNT_SECURITY`).
  - Web Push thực thụ (VAPID JWT ES256 + RFC 8291 encryption bằng thư viện `cryptography` + `httpx`, API `/notifications/push/vapid-key`, `/notifications/push/subscribe`, `/notifications/push/unsubscribe`, tự thu hồi subscription trả mã 404/410, và **không giả lập thành công** khi chưa cấu hình VAPID keys).
  - Service Worker `sw.js` chưa có listener `push` và `notificationclick`.

### 1.5. Frontend Messenger & Notifications UI (`apps/web/src/app/messages/`, `notifications/`, `AppShell.tsx`)
- **Hiện trạng `/messages`:** Giao diện 2 cột tối giản; thiếu panel chi tiết hội thoại (thành viên, ảnh/file đã gửi, tin nhắn ghim, đổi tên/ảnh nhóm, thêm/xóa/chuyển quyền/rời nhóm), thiếu tìm kiếm hội thoại & tìm kiếm tin nhắn, thiếu ghim/lưu trữ hội thoại, thiếu reply preview/cuộn tới tin trả lời, sửa/thu hồi/xóa/ghim tin, reaction & emoji picker, ghi âm & phát tin nhắn thoại, chuyển tiếp tin nhắn, tải lịch sử cuộn lên (cursor), optimistic UI có rollback và toast thông báo lỗi.
- **Hiện trạng `/notifications` & `AppShell.tsx`:** Chưa có chuông thông báo (Notification Bell + Badge + Dropdown) trên thanh điều hướng desktop/mobile, thiếu trang/bảng cài đặt `notification_preferences` và nút bật/tắt Web Push trình duyệt, thiếu liên kết nhắn tin nhanh từ hồ sơ `/u/[username]` và chia sẻ bài viết vào hộp thư trên `PostCard`.

---

## 2. Kết luận kiến trúc triển khai
- **Không tạo hệ thống trùng lặp:** Toàn bộ sẽ mở rộng trực tiếp trên `modules/messaging`, `modules/notifications`, `core_shared/ws_manager.py`, `modules/media_pipeline`, `apps/web/public/sw.js` và các trang `/messages`, `/notifications`, `/settings`.
- **Bảo toàn backward compatibility:** Giữ nguyên contract endpoint cũ (`/notifications/mark-read`, `/auth/ws-ticket`, `/conversations`, `/conversations/{id}/messages`) để toàn bộ test Prompt 01–10 tiếp tục vượt qua không lỗi.
