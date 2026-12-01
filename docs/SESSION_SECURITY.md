# VYRO SOCIAL — SESSION SECURITY & BRUTE-FORCE DEFENSE

## 1. Thiết kế JWT & Session
- **Access Token**: JWT (`HS256` mặc định, có thể cấu hình thuật toán), TTL 15 phút (`ACCESS_TOKEN_EXPIRE_MINUTES`), bắt buộc các claims `sub`, `role`, `token_type="access"`, `iss`, `aud`, `jti`, `iat`, `exp`.
- **Refresh Token**: Chuỗi ngẫu nhiên `secrets.token_urlsafe(32)`, lưu hash SHA-256 (`refresh_token_hash`) kèm `token_family_id`, `device_info`, `user_agent`, `ip_address`, `last_used_at`, `expires_at`, `revoked_at`.
- **Remember Me**: Phiên ghi nhớ giữ hạn `REFRESH_TOKEN_EXPIRE_DAYS` (mặc định 30 ngày); phiên thường đặt hạn 7 ngày.

## 2. Refresh Token Rotation & Reuse Detection
- Mỗi lần `POST /api/v1/auth/refresh`, Refresh Token cũ được đánh dấu `revoked_at = now` và phát hành cặp token mới trong cùng `token_family_id`.
- Nếu kẻ tấn công (hoặc phiên rò rỉ) dùng lại một Refresh Token đã từng bị thu hồi (`revoked_at IS NOT NULL`), hệ thống coi là **TOKEN_REUSE_DETECTED**, lập tức thu hồi **toàn bộ session còn sống trong `token_family_id` đó** và ghi `AuditLog`.

## 3. Single-Flight Refresh trên Frontend
- Trong `apps/web/src/lib/api-client.ts`, biến `refreshInFlight` đảm bảo nếu nhiều API call song song nhận `401 Unauthorized` cùng lúc, trình duyệt chỉ gửi duy nhất **1 request `/auth/refresh`**, tránh tự kích hoạt Reuse Detection do race condition.

## 4. Brute-force Protection & Account Lockout
- **IP Rate Limiting** (`core_shared/rate_limit.py` trên Redis sliding window, fallback memory khi dev):
  - `/auth/register`: tối đa 10 req / 15 phút / IP.
  - `/auth/login`: tối đa 20 req / 15 phút / IP.
  - `/auth/forgot-password` & `/auth/resend-verification`: tối đa 5 req / 15 phút / IP.
- **Account Lockout**: Sai mật khẩu liên tiếp `AUTH_MAX_FAILED_ATTEMPTS` lần (mặc định 5) sẽ khóa tạm thời tài khoản `AUTH_LOCKOUT_MINUTES` phút (mặc định 15, HTTP `423 ACCOUNT_LOCKED`) và ghi `AuditLog`.

## 5. Vô hiệu hóa phiên khi có sự kiện nhạy cảm
- Đổi mật khẩu (`POST /api/v1/auth/change-password`), Đặt lại mật khẩu (`POST /api/v1/auth/reset-password`), Vô hiệu hóa hoặc Yêu cầu xóa tài khoản sẽ **tự động thu hồi toàn bộ phiên đăng nhập đang hoạt động**.
- Người dùng có thể chủ động xem và thu hồi từng thiết bị tại `/settings/sessions` (`GET /users/me/sessions`, `DELETE /users/me/sessions/{session_id}`) hoặc đăng xuất toàn bộ (`POST /auth/logout-all`).
