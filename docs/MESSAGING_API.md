# VYRO MESSAGING & NOTIFICATIONS API REFERENCE

Tất cả endpoint REST nằm dưới prefix `/api/v1` và trả về chuẩn `ApiResponse[T]` (`{ success, data, error, meta }`). Yêu cầu Bearer JWT trừ khi ghi chú khác.

## 1. Conversations API (`/conversations`)
- `POST /api/v1/conversations` — Tạo mới hoặc mở lại hội thoại `DIRECT` (idempotent theo cặp user) / tạo `GROUP` mới (`201`).
- `GET /api/v1/conversations?q=&archived=false&limit=50` — Danh sách hội thoại (tìm kiếm theo tên nhóm/username/tin cuối, lọc chưa lưu trữ/lưu trữ, sắp xếp theo `is_pinned` + `last_message_at`).
- `GET /api/v1/conversations/{conversation_id}` — Chi tiết hội thoại, thành viên, trạng thái online/last_seen, số tin nhắn ghim.
- `PATCH /api/v1/conversations/{conversation_id}` — Đổi tên nhóm, đổi `avatar_media_id`, ghim (`is_pinned`), lưu trữ (`is_archived`), tắt thông báo (`mute_minutes`), thêm/xóa thành viên, rời nhóm (`leave`), chuyển quyền trưởng nhóm (`transfer_owner_to_user_id`), cập nhật vai trò (`role_update`).
- `POST /api/v1/conversations/{conversation_id}/members` — Thêm thành viên vào nhóm (`OWNER`/`ADMIN`).
- `DELETE /api/v1/conversations/{conversation_id}/members/{user_id}` — Xóa thành viên (`OWNER`/`ADMIN`) hoặc tự rời nhóm (`user_id == me`).

## 2. Messages, Reactions, Pins & Receipts API
- `GET /api/v1/conversations/{conversation_id}/messages?limit=50&before_id=&after_id=` — Lấy tin nhắn theo cursor pagination (`before_id`/`after_id`), tự động ẩn tin nhắn đã xóa phía người dùng (`deleted_for_user_ids`).
- `GET /api/v1/conversations/{conversation_id}/messages/search?q=&limit=30` — Tìm kiếm nội dung tin nhắn trong hội thoại.
- `GET /api/v1/conversations/{conversation_id}/pins` — Danh sách tin nhắn đã ghim.
- `GET /api/v1/conversations/{conversation_id}/attachments?limit=50` — Danh sách ảnh, video, voice và tệp đính kèm trong hội thoại.
- `POST /api/v1/conversations/{conversation_id}/messages` — Gửi tin nhắn `TEXT`, `MEDIA`, `FILE`, `VOICE`, `POST_SHARE` (hỗ trợ `reply_to_message_id`, `forwarded_from_message_id`, `client_msg_id` idempotency).
- `PATCH /api/v1/messages/{message_id}` — Chỉnh sửa tin nhắn (chủ sở hữu trong cửa sổ `15` phút, lưu lịch sử `message_edits`).
- `DELETE /api/v1/messages/{message_id}?scope=unsend|for_me` — Thu hồi cho mọi người (`unsend`, xóa nội dung & ghim) hoặc xóa chỉ phía tôi (`for_me`).
- `POST /api/v1/messages/{message_id}/reactions` / `DELETE /api/v1/messages/{message_id}/reactions?emoji=` — Thả / gỡ reaction emoji.
- `POST /api/v1/messages/{message_id}/pin` / `DELETE /api/v1/messages/{message_id}/pin` — Ghim / bỏ ghim tin nhắn.
- `POST /api/v1/conversations/{conversation_id}/delivered` — Đánh dấu đã nhận (`DELIVERED`) kèm `device_id`.
- `POST /api/v1/conversations/{conversation_id}/read` & `POST /api/v1/messages/{message_id}/read` — Đánh dấu đã đọc (`READ`) và đồng bộ `last_read_*`.
- `GET /api/v1/messages/{message_id}/receipts` — Xem chi tiết trạng thái `delivered_at`/`read_at` từng thành viên.
- `POST /api/v1/messages/{message_id}/report` — Báo cáo vi phạm (chỉ thành viên hội thoại mới được phép báo cáo).

## 3. Notifications, Preferences & Web Push API
- `GET /api/v1/notifications?notif_type=&category=&cursor=&limit=40` — Danh sách thông báo với cursor pagination và lọc theo loại/danh mục.
- `GET /api/v1/notifications/unread-count` — Lấy số lượng thông báo chưa đọc.
- `POST /api/v1/notifications/{notification_id}/read` — Đánh dấu 1 thông báo đã đọc.
- `POST /api/v1/notifications/read-all` & `POST /api/v1/notifications/mark-read` — Đánh dấu nhiều/tất cả đã đọc.
- `DELETE /api/v1/notifications/{notification_id}` — Xóa thông báo của người dùng.
- `GET /api/v1/notification-preferences` & `PATCH /api/v1/notification-preferences` — Cài đặt bật/tắt `in_app_enabled`, `web_push_enabled`, `mute_minutes` và từng loại thông báo.
- `GET /api/v1/notifications/push/vapid-key` — Lấy trạng thái cấu hình và VAPID public key.
- `GET /api/v1/notifications/push/subscriptions` — Liệt kê thiết bị đăng ký push đang hoạt động.
- `POST /api/v1/notifications/push/subscribe` & `DELETE /api/v1/notifications/push/unsubscribe` — Đăng ký hoặc thu hồi push subscription thiết bị.
