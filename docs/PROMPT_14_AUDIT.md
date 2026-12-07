# PROMPT 14 — SECURITY, PRIVACY & PERSONAL DATA CONTROL AUDIT

**Ngày kiểm tra**: 2026-12-07  
**Repository**: `vyro-social` (nhánh `main`)  
**Cơ sở đánh giá**: Kiểm tra trực tiếp mã nguồn `apps/api/src/`, migrations `0001..0016` và frontend `apps/web/src/`.

---

## 1. Bảng phân loại trạng thái hiện tại

| Thành phần | Trạng thái | Bằng chứng từ source code & Đánh giá chi tiết |
|---|---|---|
| Password Hashing & Validation | **ĐÃ CÓ** | `core_shared/auth_crypto.py` dùng `Argon2id` (`time_cost=3, memory_cost=65536, parallelism=1`). Không log mật khẩu plaintext. |
| JWT Access & Refresh Tokens | **ĐÃ CÓ NHƯNG CẦN NÂNG CẤP** | `auth_crypto.py` ký `HS256` kèm `iss`, `aud`, `jti`, `exp` (15m) và refresh SHA-256 rotation + reuse detection (`users_auth/service.py:472-547`). Tuy nhiên: (1) Access token chưa gắn `sid` (session ID) nên thu hồi session không chặn ngay access token còn hạn; (2) `main.py` chưa chặn khởi chạy ở `app_env == "production"` nếu dùng default `jwt_secret_key` / `s3_secret_key`; (3) `resend-verification` trả `dev_otp_preview` chưa khóa theo môi trường dev/test. |
| OAuth 2.0 (Google PKCE) | **ĐÃ CÓ NHƯNG CHƯA CHẶT** | `users_auth/service.py:878` kiểm tra JWT `state`, đổi code server-side. Cần bổ sung kiểm tra claim `purpose == "oauth_state"` và validate redirect URI allowlist chặt chẽ. |
| Session & Device Management | **ĐÃ CÓ MỘT PHẦN** | `AuthSession` lưu `device_info`, `user_agent`, `ip_address`, `token_family_id`, `revoked_at`. `GET/DELETE /users/me/sessions` & `/settings/sessions` đã hoạt động. Thiếu `POST /users/me/sessions/revoke-all` (giữ phiên hiện tại hoặc thu hồi tất cả trừ hiện tại), cảnh báo đăng nhập từ thiết bị/IP mới, và ràng buộc kiểm tra session active ngay trong `get_current_user`. |
| Multi-Factor Authentication (MFA/TOTP) | **CHƯA CÓ** | Chưa có bảng `mfa_settings`, `mfa_recovery_codes`, endpoint `/users/me/mfa/*`, bước challenge MFA khi login, hay giao diện `/settings/security/mfa`. |
| Email, Username & Sensitive Change Security | **CHƯA CÓ ĐẦY ĐỦ** | Đã có `change-password` và `forgot/reset-password`, nhưng chưa có flow `POST /users/me/change-email` (re-auth + OTP xác thực email mới), `POST /users/me/change-username` với audit & rate-limit, và `GET /users/me/security-events`. |
| Privacy Settings & Enforcement | **ĐANG TRIỂN KHAI / CHƯA ĐẦY ĐỦ** | `UserPrivacySetting` (`users_auth/models.py:92`) mới có 7 trường (`is_private_account`, `who_can_comment`, `who_can_message`, `show_liked_posts`, `show_online_status`, `allow_ai_memory`, `allow_personalized_feed`). Thiếu kiểm soát: `who_can_mention`, `who_can_tag`, `who_can_follow`, `who_can_add_to_group`, `show_followers_list`, `show_following_list`, `show_activity_status`, `allow_profile_discovery`, `default_post_visibility`. |
| Private Account & Follow Requests | **ĐÃ CÓ MỘT PHẦN** | `UserFollow` (`PENDING`/`ACCEPTED`), `GET /users/me/follow-requests`, `/approve`, `/reject` đã hoạt động. Thiếu endpoint xóa người đang theo dõi (`DELETE /users/me/followers/{follower_id}`), endpoint hủy yêu cầu follow và đồng bộ alias `/accept`. |
| Account Data Export | **CHƯA CÓ** | Chưa có bảng `data_export_requests`, endpoint `/users/me/data-export*`, worker đóng gói dữ liệu cá nhân (cô lập hoàn toàn dữ liệu người khác & secrets), signed download có thời hạn và trang `/settings/account/data`. |
| Account Deactivation & Deletion | **ĐANG TRIỂN KHAI (CHƯA HOÀN CHỈNH)** | `User` có `deactivated_at`, `deletion_requested_at`. Endpoint `POST /users/me/deactivate` và `POST /users/me/delete-request` chỉ đánh dấu `DEACTIVATED` và logout — thiếu kích hoạt lại tài khoản (`reactivate`), thiếu hủy xóa trong grace period (`POST /users/me/deletion/cancel`), và thiếu `data_deletion_jobs` thực thi xóa/ẩn danh hóa dữ liệu xuyên suốt các bảng (posts, media, search, AI, notifications, push). |
| Personal Data Retention Framework | **CHƯA CÓ** | Chưa có bảng `data_retention_policies`, chính sách thời hạn lưu trữ rõ ràng theo từng loại dữ liệu, và cơ chế cleanup định kỳ / thủ công có kiểm soát legal hold. |
| Media Privacy & Storage Security | **ĐÃ CÓ NHƯNG CẦN NÂNG CẤP** | Đã tách `quarantine`/`public`/`private` buckets và kiểm tra quyền sở hữu ở `GET /media/{id}/private/{variant}` (`media_pipeline/router.py:245`). Tuy nhiên khi `storage_backend == "local"`, `CDNDeliveryService` chưa sinh HMAC signed token có thời hạn (`is_signed=False`), cần nâng cấp signed URL có `expires` & HMAC-SHA256 + xác minh EXIF stripping. |
| AI Privacy & Memory Control | **ĐÃ CÓ MỘT PHẦN** | Đã có `allow_ai_memory`, `allow_personalized_feed`, và CRUD conversation/memory ở `ai_studio`. Cần bổ sung endpoint/UI tổng hợp kiểm soát dữ liệu AI cá nhân, xóa toàn bộ AI memory & embeddings theo yêu cầu xóa dữ liệu. |
| Security & Privacy Audit Logs | **ĐÃ CÓ MỘT PHẦN** | `Trust & Safety` có `ModerationAuditLog` và `users_auth` có `AuditLog`. Cần tách/chuẩn hóa `privacy_audit_logs` & `account_security_events` kèm bảo vệ chỉ đọc, lưu `request_id` và redact tuyệt đối token/mật khẩu. |
| Frontend Settings Center | **ĐÃ CÓ CƠ BẢN** | Hiện mới có `/settings`, `/settings/profile`, `/settings/security`, `/settings/sessions`, `/settings/safety`, `/settings/notifications`. Thiếu `/settings/privacy`, `/settings/security/sessions`, `/settings/security/mfa`, `/settings/account`, `/settings/account/data`, `/settings/account/deletion`. |

---

## 2. Kết luận ưu tiên triển khai Prompt 14

1. **Siết chặt nền tảng bảo mật (`core_shared` & `users_auth`)**: Fail-closed production secrets, gắn `sid` vào JWT access token để thu hồi session có hiệu lực tức thời, khóa `dev_otp_preview` khỏi production, chuẩn hóa OAuth state verification & HMAC signed local private media URLs.
2. **Mở rộng Privacy Settings, Follow & Interaction Controls**: Nâng cấp `user_privacy_settings` và thực thi ở tầng backend (`social_feed`, `messaging`, `discovery_search`, `users_auth`).
3. **Triển khai MFA (TOTP + One-time Recovery Codes)**, đổi Email/Username an toàn (re-auth + OTP), và nhật ký sự kiện bảo mật (`account_security_events`).
4. **Hoàn thiện Data Export, Account Deactivation/Reactivation, Deletion Pipeline (`data_deletion_jobs`) & Retention Framework (`data_retention_policies`)**, cùng toàn bộ Privacy Audit Logs (`privacy_audit_logs`).
5. **Hoàn thiện Frontend UI**: Bổ sung đầy đủ các route `/settings/privacy`, `/settings/security/sessions`, `/settings/security/mfa`, `/settings/account`, `/settings/account/data`, `/settings/account/deletion` kết nối 100% API thật, giữ tương thích mọi đường dẫn cũ (`/settings`, `/settings/security`, `/settings/sessions`).
