# VYRO MESSAGING & REAL-TIME ARCHITECTURE (PROMPT 11)

## 1. Tổng quan kiến trúc
Hệ thống **VYRO Real-Time Messaging & Notification Ecosystem** được triển khai trực tiếp bên trong FastAPI Modular Monolith (`apps/api/src/modules/messaging`, `apps/api/src/modules/notifications`, `apps/api/src/core_shared/ws_manager.py`) và Next.js App Router (`apps/web`), sử dụng lại các thành phần cốt lõi đã có:
- **Authentication & Privacy:** `modules/users_auth/dependencies.py` & `UsersFacade` (`can_message_user`, `is_blocked_pair`, `get_show_online_map`).
- **Media Pipeline:** `modules/media_pipeline/` hỗ trợ `IMAGE`, `VIDEO`, `AUDIO` (tin nhắn thoại) và `DOCUMENT` (tệp đính kèm an toàn), kiểm tra magic bytes, quét ClamAV (nếu bật) và kiểm soát truy cập `PRIVATE` cho thành viên hội thoại.
- **Realtime Transport:** `core_shared/ws_manager.py` & `modules/messaging/ws_router.py` qua `/ws/v1` với Redis Pub/Sub (`user:*`) cho mô hình multi-instance và fallback bộ nhớ cục bộ khi dev.
- **Event Bus:** `core_shared/event_bus.py` phát sự kiện miền bất đồng bộ (`message.sent`, `conversation.member_added`, `post.commented`, `ai_agent.task_finished`, `account.security_alert`, ...).

## 2. Sơ đồ luồng dữ liệu
1. **Gửi tin nhắn:** Client gửi `POST /api/v1/conversations/{id}/messages` kèm `client_msg_id` (UUID idempotency). `MessagingService` kiểm tra tư cách thành viên, quan hệ chặn, rate limit và media readiness, lưu `Message` (`SENT`), cập nhật `conversations.last_message_*`, phát WebSocket `message:new` tới toàn bộ thiết bị của thành viên đang kết nối và đẩy `DomainEvent("message.sent")`.
2. **Trạng thái tin nhắn (SENT -> DELIVERED -> READ):**
   - Thiết bị nhận `message:new` gọi `POST /conversations/{id}/delivered` -> upsert `message_read_receipts.delivered_at` -> nâng `status = DELIVERED` -> broadcast `message:delivered`.
   - Khi người dùng mở xem tin nhắn -> gọi `POST /messages/{id}/read` hoặc `POST /conversations/{id}/read` -> upsert `message_read_receipts.read_at` (không trùng lặp), cập nhật `conversation_members.last_read_*` -> nâng `status = READ` -> broadcast `message:read` cho cả đối phương và các thiết bị khác của chính người đọc.
3. **Database Schema (13 bảng — Migration `0004` + `0014_phase10_messaging_notifications`):**
   - Messaging: `conversations`, `conversation_members`, `messages`, `message_attachments`, `message_reactions`, `message_read_receipts`, `message_pins`, `message_edits`, `user_presence`.
   - Notifications & Push: `notifications`, `notification_preferences`, `notification_deliveries`, `device_subscriptions`.
4. **Chống N+1 Queries:**
   - `_hydrate_conversations` và `_hydrate_messages` tải theo lô (`IN (...)`) toàn bộ thành viên, trạng thái online/presence, ảnh đại diện, attachments, reactions, pins, reply snippets và read receipts chỉ trong số lượng truy vấn hằng số.
