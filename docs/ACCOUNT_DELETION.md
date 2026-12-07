# VYRO ACCOUNT DEACTIVATION & PERMANENT DELETION WORKFLOW (Prompt 14)

## 1. Tạm vô hiệu hóa & Kích hoạt lại
- `POST /api/v1/users/me/deactivation`: Yêu cầu xác thực mật khẩu hiện tại, chuyển `users.status = "DEACTIVATED"`, ghi `deactivated_at` và thu hồi toàn bộ phiên đăng nhập. Không cho phép dùng tự vô hiệu hóa để lách trạng thái `SUSPENDED` / `BANNED`.
- `POST /api/v1/auth/reactivate` (hoặc `/users/me/reactivate`): Xác thực mật khẩu + mã MFA (nếu bật), khôi phục trạng thái `ACTIVE` nếu tài khoản chưa bước vào giai đoạn `DELETION_PROCESSING`/`COMPLETED`.

## 2. Quy trình Xóa Tài khoản Vĩnh viễn (`/settings/account/deletion`)
1. `POST /api/v1/users/me/deletion`: Yêu cầu re-authentication mật khẩu và cụm từ xác nhận `"XOA TAI KHOAN"`. Tạo bản ghi `account_deletion_requests` ở trạng thái **`GRACE_PERIOD`** với thời hạn ân hạn **30 ngày** (`grace_period_ends_at`), ghi nhận audit log.
2. `POST /api/v1/users/me/deletion/cancel`: Trong 30 ngày ân hạn, người dùng có thể hủy bỏ hoàn toàn yêu cầu xóa (`status = "CANCELLED"`).
3. `execute_account_deletion` (tự động qua ARQ `run_retention_cleanup_job` hoặc flag thực thi tức thì): chuyển sang `DELETION_PROCESSING` -> `COMPLETED` và ghi sổ kết quả từng phân hệ vào `data_deletion_jobs`:
   - `MEDIA_STORAGE`: Xóa object storage của mọi `MediaVariant` và đánh dấu `MediaAsset` đã xóa.
   - `SOCIAL_FEED`: Đánh dấu `DELETED` & ẩn danh nội dung bài viết/bình luận, xóa likes/bookmarks/watch events/shares.
   - `MESSAGING`: Rời các nhóm chat, thu hồi nội dung tin nhắn gửi, xóa receipts.
   - `NOTIFICATIONS`: Xóa toàn bộ thông báo, tùy chọn và push subscription.
   - `AI_SEARCH_DISCOVERY`: Xóa AI threads, messages, memories, calendars, tasks, `UserInterestProfile`, `SearchHistory`, `SearchDocument`.
   - `TRUST_SAFETY_LEGAL_HOLD`: Bảo tồn các bản ghi `ModerationAuditLog`, `PrivacyAuditLog`, `UserViolation` theo nghĩa vụ pháp lý (Legal Hold Exempt).
   - `USER_AUTH`: Ẩn danh email/username/profile, xóa password hash, OAuth, MFA và toàn bộ sessions.
