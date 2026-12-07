# VYRO MFA / TOTP IMPLEMENTATION (Prompt 14)

## 1. Chuẩn Mật mã & Lưu trữ An toàn
Cài đặt thuần chuẩn tại `apps/api/src/modules/privacy_security/crypto.py`:
- **TOTP RFC 6238:** SHA-1 HMAC, bước 30 giây, 6 chữ số, cửa sổ trượt ±1 bước (`valid_window=1`) chống lệch đồng hồ nhẹ, tạo secret Base32 160-bit (`secrets.token_bytes(20)`).
- **Mã hóa at-rest:** Secret TOTP được mã hóa AEAD bằng Fernet (`cryptography.fernet.Fernet`, dẫn xuất khóa SHA-256 từ `settings.jwt_secret_key`) trước khi lưu vào `mfa_settings.pending_secret_encrypted` và `mfa_settings.totp_secret_encrypted`. Không lưu secret dạng plaintext trong DB.
- **Recovery Codes:** Sinh 8 mã ngẫu nhiên định dạng `XXXX-XXXX` (bảng chữ cái không gây nhầm lẫn), chỉ lưu **SHA-256 hash** trong bảng `mfa_recovery_codes` với cột `used_at` bảo đảm sử dụng đúng 1 lần.

## 2. Luồng Thiết lập & Quản lý (`/settings/security/mfa`)
1. `POST /users/me/mfa/setup`: Xác thực mật khẩu (nếu tài khoản có mật khẩu), tạo pending secret, trả về Base32 secret & `otpauth://totp/VYRO:...` (có hiệu lực 15 phút).
2. `POST /users/me/mfa/verify`: Kiểm tra mã TOTP 6 chữ số từ Authenticator app -> kích hoạt `is_enabled=True` và trả về 8 Recovery Codes duy nhất một lần.
3. `POST /users/me/mfa/recovery-codes/regenerate`: Yêu cầu mật khẩu + mã TOTP hợp lệ -> hủy toàn bộ mã cũ chưa dùng và phát hành 8 mã mới.
4. `DELETE /users/me/mfa`: Yêu cầu mật khẩu + mã TOTP hoặc Recovery Code hợp lệ để tắt MFA.

## 3. Tích hợp Challenge vào Đăng nhập (`/login`)
- Khi user bật MFA đăng nhập bằng mật khẩu tại `POST /auth/login`: nếu đúng mật khẩu, backend không cấp Access/Refresh Token ngay mà trả `403 MFA_REQUIRED` kèm JWT `challenge_token` (`purpose="mfa_challenge"`, TTL ngắn).
- Frontend `/login` tự động chuyển sang bước nhập mã TOTP 6 chữ số hoặc Recovery Code và gửi `POST /auth/mfa/verify`.
- Sau khi xác minh thành công, backend cấp session mới với `mfa_verified=True` và ghi nhận sự kiện bảo mật.
