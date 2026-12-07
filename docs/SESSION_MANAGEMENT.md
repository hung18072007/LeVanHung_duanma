# VYRO SESSION & DEVICE MANAGEMENT (Prompt 14)

## 1. Cấu trúc Phiên & Ràng buộc JWT `sid`
- Bảng `auth_sessions` (`apps/api/src/modules/users_auth/models.py`) lưu: `id`, `user_id`, `refresh_token_hash` (SHA-256), `token_family_id`, `device_info`, `device_label` (phân giải bởi `summarize_device`), `ip_address`, `mfa_verified`, `expires_at`, `last_used_at`, `revoked_at`.
- Mỗi Access Token JWT chứa claim `sid` (`session_id`) gắn trực tiếp với bản ghi `AuthSession.id`.

## 2. Thu hồi Phiên Tức thì (Immediate Invalidation)
- Trong `apps/api/src/modules/users_auth/dependencies.py` (`_load_active_user`), mọi request mang Access Token có `sid` đều được đối chiếu trạng thái `AuthSession.revoked_at is None` và `expires_at > now`.
- Khi người dùng bấm thu hồi một phiên (`DELETE /users/me/sessions/{id}`) hoặc đăng xuất tất cả thiết bị (`POST /users/me/sessions/revoke-all` / `POST /auth/logout-all`), cả Access Token còn hạn lẫn Refresh Token của phiên đó đều bị từ chối ngay lập tức với HTTP `401 SESSION_REVOKED`.

## 3. Refresh Token Rotation & Reuse Detection
- `POST /auth/refresh` cấp cặp `AuthTokenOut` mới (gắn `sid` mới, cùng `token_family_id`) và thu hồi token cũ bằng `revoked_at = now`.
- Nếu Refresh Token đã thu hồi bị phát hiện sử dụng lại (replay attack), toàn bộ `token_family_id` bị thu hồi lập tức để cô lập thiết bị bị xâm phạm.

## 4. Giao diện Quản lý Thiết bị
- Frontend route `/settings/security/sessions` (tương thích `/settings/sessions`) hiển thị danh sách thiết bị, nhãn trình duyệt/OS, huy hiệu `Thiết bị hiện tại`, huy hiệu `Đã xác thực MFA`, IP/thời điểm hoạt động cuối, nút thu hồi từng phiên và nút **Đăng xuất thiết bị khác** (`keep_current: true`) hoặc **Đăng xuất tất cả**.
