# VYRO SOCIAL — USER MANAGEMENT & ACCOUNT LIFECYCLE

## 1. Cấu trúc dữ liệu người dùng (`users_auth/models.py`)
- **`users`**: Lưu danh tính & trạng thái bảo mật (`id` UUIDv7, `email` unique lowercase, `username` unique lowercase, `full_name`, `password_hash` nullable cho OAuth-only, `role`, `status`, `failed_login_attempts`, `locked_until`, `accepted_terms_at`, `email_verified_at`, `suspended_until`, `deactivated_at`, `deletion_requested_at`, `last_login_at`, `deleted_at`).
- **`user_profiles`**: Lưu dữ liệu hiển thị công khai (`display_name`, `bio`, `website_url`, `avatar_url`, `cover_url`, `is_verified`, bộ đếm `followers_count`, `following_count`, `posts_count`, `likes_received_count`).
- **`user_privacy_settings`**: Thiết lập quyền riêng tư tài khoản (`is_private_account`, `who_can_comment`, `who_can_message`, `show_liked_posts`, `show_online_status`, `allow_ai_memory`, `allow_personalized_feed`).
- **`user_follows` & `user_blocks`**: Quan hệ theo dõi (tự động `PENDING` khi tài khoản riêng tư) và chặn hai chiều.

## 2. API Người dùng chính
- `GET /api/v1/users/me`: Lấy hồ sơ đầy đủ của người dùng đang đăng nhập.
- `PATCH /api/v1/users/me` & `PATCH /api/v1/users/me/profile`: Cập nhật `full_name`, `display_name`, `bio`, `website_url`, ảnh đại diện/ảnh bìa.
- `GET /api/v1/users/{username}`: Xem hồ sơ công khai hoặc theo ngữ cảnh viewer (tôn trọng block & private account).
- `GET / PATCH /api/v1/users/me/privacy`: Đọc và cập nhật cài đặt quyền riêng tư.
- `POST /api/v1/users/me/deactivate`: Tạm vô hiệu hóa tài khoản (tự động thu hồi mọi phiên; đăng nhập lại sẽ khôi phục).
- `POST /api/v1/users/me/delete-request` & `DELETE /api/v1/users/me/account`: Yêu cầu xóa tài khoản có ân hạn **30 ngày** (yêu cầu xác nhận mật khẩu nếu có password) và đăng xuất toàn bộ thiết bị.

## 3. Giao diện Frontend
- `/profile` & `/u/[username]`: Xem hồ sơ cá nhân & người dùng khác.
- `/settings`: Quyền riêng tư & quản lý tài khoản.
- `/settings/profile`: Chỉnh sửa họ tên, tên hiển thị, bio, liên kết cá nhân.
- `/settings/security`: Xem trạng thái xác thực, vai trò RBAC, đổi mật khẩu.
- `/settings/sessions`: Xem và thu hồi các thiết bị đăng nhập.
