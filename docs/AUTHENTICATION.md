# VYRO SOCIAL — AUTHENTICATION ARCHITECTURE

## 1. Tổng quan luồng xác thực
VYRO sử dụng kiến trúc **JWT Access Token ngắn hạn (15 phút)** kết hợp **Opaque Refresh Token có xoay vòng (Token Rotation + Reuse Detection)** lưu hash SHA-256 trong bảng `auth_sessions`.

```text
Frontend (Next.js App Router)
  │  POST /api/v1/auth/login (email/username + password + remember_me)
  ▼
FastAPI Router (`modules/users_auth/router.py`)
  │  Rate limit theo IP (20 req / 15m)
  ▼
UsersAuthService (`modules/users_auth/service.py`)
  ├─ Kiểm tra account lockout (`locked_until`)
  ├─ Verify Argon2id (`time_cost=3, memory_cost=65536, parallelism=1`)
  ├─ Kiểm tra `status` (`PENDING_VERIFY` -> 403, `BANNED` -> 403, `SUSPENDED` -> 403)
  ├─ Ghi `AuditLog` (`LOGIN_SUCCESS` / `LOGIN_FAILED` / `ACCOUNT_LOCKED`)
  └─ Cấp Access JWT + Refresh Token + Set HttpOnly Cookie `vyro_refresh_token`
```

## 2. Password Hashing & Validation
- Thuật toán: **Argon2id** (`argon2-cffi`, `time_cost=3`, `memory_cost=64 MiB`, `parallelism=1`).
- Không lưu mật khẩu dạng văn bản thuần (plaintext) ở bất kỳ đâu; log và `AuditLog` tuyệt đối không ghi password, OTP hay token.
- Chính sách mật khẩu (`validate_password_strength`): 8–128 ký tự, tối thiểu 1 chữ thường, 1 chữ hoa, 1 chữ số; giao diện hỗ trợ đánh giá thêm ký tự đặc biệt để tăng điểm mạnh.

## 3. Email Verification & Password Reset
- OTP xác thực email gồm 6 chữ số tạo bằng `secrets.randbelow(10**6)` (CSPRNG).
- Reset password token tạo bằng `secrets.token_urlsafe(24)`.
- Tất cả token chỉ lưu `sha256_hex(f"{purpose}:{raw_code}")` trong `verification_tokens`, hết hạn sau **15 phút** và đánh dấu `consumed_at` khi dùng (one-time use).
- Chế độ gửi email (`core_shared/email_sender.py`): gửi thật qua SMTP khi cấu hình `SMTP_HOST`, ngược lại ghi vào in-memory outbox & log metadata an toàn khi dev/test.

## 4. Google OAuth 2.0 (PKCE)
- Hỗ trợ PKCE (`S256`) qua `GET /api/v1/auth/oauth/google/url` (hoặc `/api/v1/auth/google/login`) và `POST /api/v1/auth/oauth/google/callback` (hoặc `GET /api/v1/auth/google/callback`).
- State được ký JWT ngắn hạn (10 phút) để chống CSRF mà không phụ thuộc cookie bên thứ ba.
- Tự động tạo tài khoản hoặc liên kết `oauth_accounts` khi Google xác nhận `email_verified = true`.
