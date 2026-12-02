# VYRO NOTIFICATION CENTER & WEB PUSH SYSTEM

## 1. Các loại thông báo được hỗ trợ
- `NEW_MESSAGE` (`MESSAGE`): Tin nhắn mới (tôn trọng trạng thái mute của hội thoại, cửa sổ dedup 20s theo `(conv_id, sender_id)`).
- `COMMENT_MENTION` (`SOCIAL`): Tự động trích xuất `@username` từ nội dung bình luận bài viết, bỏ qua chính tác giả, cặp user đã chặn và chống trùng với người nhận bình luận chính.
- `FOLLOW`, `POST_LIKE`, `COMMENT`, `REPLY`, `POST_SHARE` (`SOCIAL`): Các tương tác mạng xã hội qua Domain Event Bus.
- `GROUP_INVITE` (`GROUP`): Khi được thêm vào cuộc trò chuyện nhóm.
- `AI_AGENT_APPROVAL`, `AI_AGENT_RESULT` (`AI_AGENT`): Khi tác vụ AI Agent chờ phê duyệt hoặc hoàn tất/thất bại.
- `ACCOUNT_SECURITY` (`ACCOUNT`): Cảnh báo khi mật khẩu được thay đổi hoặc đặt lại (`PASSWORD_CHANGED`, `PASSWORD_RESET`).
- `SYSTEM` (`SYSTEM`): Thông báo hệ thống.

## 2. Đồng bộ đa thiết bị & Cài đặt cá nhân
- Mọi thao tác đọc (`POST /notifications/{id}/read`, `POST /notifications/read-all`, `POST /notifications/mark-read`) hoặc xóa (`DELETE /notifications/{id}`) đều phát `notification:sync` tới tất cả tab/thiết bị đang mở của người dùng.
- `notification_preferences` lưu bật/tắt `in_app_enabled`, `web_push_enabled`, `mute_all_until` và bảng cấu hình chi tiết từng `notif_type`.

## 3. PWA Web Push (RFC 8291 + RFC 8292 VAPID)
- **Triển khai thực thụ:** `modules/notifications/push_service.py` ký VAPID JWT (`ES256`) và mã hóa payload theo chuẩn `aes128gcm` bằng thư viện `cryptography`, gửi HTTP POST qua `httpx.AsyncClient` tới Push Service của trình duyệt.
- **Service Worker (`apps/web/public/sw.js`):** Lắng nghe sự kiện `push` để hiển thị thông báo và `notificationclick` để mở/chuyển hướng tab ứng dụng.
- **Bảo mật nội dung mặc định:** Thông báo Web Push của `NEW_MESSAGE` chỉ gửi `"Bạn có tin nhắn mới từ <tên>"`, **không** đính kèm nội dung tin nhắn nhạy cảm.
- **Trung thực & thu hồi:**
  - Nếu chưa cấu hình `VAPID_PUBLIC_KEY` / `VAPID_PRIVATE_KEY`, hệ thống ghi trạng thái `SKIPPED_UNCONFIGURED` vào `notification_deliveries` và **không** giả lập thành công; ứng dụng tiếp tục chạy bằng in-app notification + WebSocket.
  - Nếu Push Service trả về HTTP `404` hoặc `410 Gone`, subscription được đánh dấu `is_active = False`, `revoked_at = now` và delivery ghi nhận `REVOKED`.
