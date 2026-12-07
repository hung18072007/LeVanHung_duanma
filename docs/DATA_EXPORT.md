# VYRO PERSONAL DATA EXPORT (Prompt 14)

## 1. Quy trình Xuất Dữ liệu (`DataLifecycleService`)
Người dùng truy cập `/settings/account/data` hoặc gọi API:
- `POST /api/v1/users/me/data-export`: Chọn nhóm dữ liệu cần xuất (`profile`, `posts`, `comments`, `likes`, `bookmarks`, `follows`, `search_history`, `conversations_metadata`, `ai_data`, `media_references`, `security_events`). Rate-limit 10 yêu cầu/giờ.
- `GET /api/v1/users/me/data-export`: Liệt kê các gói export không ở trạng thái `DELETED`.
- `GET /api/v1/users/me/data-export/{id}` & `/download?expires=...&sig=...`: Xem chi tiết và tải archive JSON.
- `DELETE /api/v1/users/me/data-export/{id}`: Xóa file khỏi kho lưu trữ riêng tư và đánh dấu `DELETED`.

## 2. Cô lập & Bảo mật Dữ liệu (Strict Isolation)
- **Chỉ xuất dữ liệu sở hữu bởi chủ tài khoản:** Tuyệt đối không truy xuất `password_hash`, encrypted TOTP secrets, recovery code hashes, internal moderation notes, hay nội dung tin nhắn riêng tư do người dùng khác gửi (phần `conversations_metadata` chỉ liệt kê metadata phòng chat mà user tham gia và đếm số tin nhắn do chính user gửi).
- **Private Bucket & Signed URL:** Tệp JSON lưu tại `private_bucket` dưới đường dẫn `exports/{user_id}/{export_id}.json`. URL tải chứa chữ ký HMAC-SHA256 + `expires` (hiệu lực 24 giờ).
- **Kiểm soát 2 lớp:** Endpoint `/download` yêu cầu đồng thời **Authentication của chính chủ sở hữu (`row.user_id == current_user.id`)** VÀ **chữ ký HMAC `expires` + `sig` hợp lệ**. Người dùng khác hoặc liên kết giả mạo/quá hạn đều bị từ chối với HTTP `403`.
