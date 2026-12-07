# VYRO ACCOUNT SECURITY & HARDENING (Prompt 14)

## 1. Cấu hình & Fail-Closed Secrets
- Trong `apps/api/src/main.py`, `_validate_production_secrets(settings)` chạy ngay khi khởi tạo ứng dụng (`create_app`).
- Khi `app_env == "production"`, hệ thống từ chối khởi động (`RuntimeError`) nếu `jwt_secret_key` ngắn hơn 32 ký tự / mang giá trị mặc định `dev-only*` hoặc `s3_secret_key == "vyro-minio-secret"`.
- Giá trị `dev_otp_preview` chỉ được trả về khi `app_env in ("development", "test")`.

## 2. Xác thực, OAuth & Chống CSRF
- **Password Hashing:** Argon2id (`core_shared/auth_crypto.py`), yêu cầu độ mạnh tối thiểu 8–128 ký tự (chữ hoa, chữ thường, số).
- **Brute-Force Lockout & Rate Limiting:** Khóa tài khoản tạm thời sau số lần đăng nhập sai liên tiếp và giới hạn tần suất qua `rate_limiter` theo IP + định danh.
- **OAuth State Validation:** `UsersAuthService.google_oauth_callback` xác thực `purpose == "oauth_state"` trên JWT state, ngăn chặn token confusion.
- **CSRF Origin Check:** Endpoint cookie-based `/auth/refresh` từ chối mọi `Origin` không nằm trong `settings.allowed_origins` với `403 CSRF_ORIGIN_DENIED`.

## 3. Bảo vệ Thay đổi Nhạy cảm & Nhật ký Bảo mật
Mọi thay đổi nhạy cảm đều yêu cầu **Password Re-authentication**, ghi nhận vào `account_security_events` và `privacy_audit_logs`, và thu hồi phiên cũ khi cần:
- `POST /users/me/change-password`: Xác thực mật khẩu cũ, đổi Argon2id hash, thu hồi toàn bộ phiên hiện có.
- `POST /users/me/change-email` + `POST /users/me/change-email/verify`: Xác thực mật khẩu, gửi OTP SHA-256 hash 15 phút tới hộp thư mới qua `email_change_requests`, đổi email khi OTP hợp lệ và thu hồi các phiên khác.
- `POST /users/me/change-username`: Xác thực mật khẩu, kiểm tra ràng buộc `^[a-z0-9_.]{3,30}$` và danh sách username bảo lưu.
- `GET /users/me/security-events`: Cho phép người dùng theo dõi lịch sử đăng nhập thiết bị mới, thất bại MFA, thay đổi mật khẩu/email/username.

## 4. Private Media & Export Signature
`sign_local_media_token` & `verify_local_media_token` (`apps/api/src/modules/privacy_security/crypto.py`) dùng HMAC-SHA256 + `hmac.compare_digest` với mốc `expires_ts` bắt buộc để ngăn truy cập trái phép hoặc liên kết quá hạn (`403 INVALID_MEDIA_SIGNATURE` / `403 INVALID_EXPORT_SIGNATURE`).
