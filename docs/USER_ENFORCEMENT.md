# VYRO USER VIOLATION & ENFORCEMENT SYSTEM

## 1. Các mức xử lý vi phạm (`UserViolation.enforcement_level`)
1. `WARNING` — Cảnh báo chính thức (không khóa tài khoản).
2. `VISIBILITY_RESTRICTION` — Giảm phân phối / giới hạn hiển thị bài viết (`moderation_status = LIMITED`).
3. `CONTENT_REMOVAL` — Gỡ nội dung vi phạm (`moderation_status = REMOVED`, soft delete).
4. `COMMENT_RESTRICTION` — Hạn chế bình luận tạm thời (kiểm tra tự động tại `POST /posts/{id}/comments`).
5. `MESSAGING_RESTRICTION` — Hạn chế nhắn tin tạm thời (kiểm tra tự động tại `POST /conversations/{id}/messages`).
6. `TEMPORARY_SUSPENSION` — Tạm khóa tài khoản (`User.status = SUSPENDED`, `suspended_until`, tạo `UserSuspension`).
7. `PERMANENT_SUSPENSION` — Khóa vĩnh viễn (`User.status = BANNED`, chỉ `ADMIN`/`SUPER_ADMIN` được phép áp dụng).

## 2. Cơ chế tự động hết hạn & khôi phục
- Hàm `expire_due_enforcements(session, user_id)` chạy trong:
  - `_load_active_user` (`users_auth/dependencies.py`)
  - `has_active_enforcement` (`trust_safety/policies.py`)
  - `list_my_violations` / `get_account_safety_status` / `admin_user_safety_summary`
- Khi `ends_at <= now`: `UserSuspension.status` chuyển thành `EXPIRED`, `User.status` tự động phục hồi thành `ACTIVE`, `User.suspended_until = None`, đồng thời phát thông báo `RESTRICTION_EXPIRED`.
