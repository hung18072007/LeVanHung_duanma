# VYRO SOCIAL — AUTHORIZATION & RBAC

## 1. Mô hình Role & Permission (`users_auth/dependencies.py`)
VYRO triển khai **Role-Based Access Control (RBAC)** chuẩn hóa theo vai trò (`USER`, `CREATOR`, `MODERATOR`, `ADMIN`, `SUPER_ADMIN`) và kiểm tra quyền chi tiết theo thao tác (`require_permission`).

| Role | Quyền nổi bật |
| --- | --- |
| `USER` | `post:create`, `post:edit_own`, `post:delete_own`, `comment:create`, `comment:delete_own`, `message:send`, `ai:use`, `profile:edit_own`, `session:manage_own` |
| `CREATOR` | Toàn bộ quyền `USER` + `creator:monetize`, `creator:analytics` |
| `MODERATOR` | Toàn bộ quyền `USER` + `admin:overview`, `moderation:review`, `moderation:suspend_user`, `moderation:delete_content` |
| `ADMIN` | Quyền `CREATOR` + `MODERATOR` + `admin:users_manage`, `admin:config_manage`, `admin:audit_read`, `admin:payout_manage`, `admin:ai_manage` |
| `SUPER_ADMIN` | Wildcard `*` (toàn quyền hệ thống) |

## 2. FastAPI Guards
- `get_current_user`: Yêu cầu Bearer JWT hợp lệ (`sub`, `role`, `iss`, `aud`, `token_type="access"`, `jti`, `exp`, `iat`), tải user chưa bị xóa từ DB, từ chối tài khoản `PENDING_VERIFY` / `SUSPENDED` / `BANNED`.
- `get_optional_user`: Trả `None` với khách vãng lai ở các endpoint public feed/profile.
- `require_roles(*roles)`: Guard theo danh sách vai trò chuẩn hóa không phân biệt hoa thường.
- `require_permission(*permissions)`: Guard theo ma trận quyền chi tiết (`ROLE_PERMISSIONS`), ví dụ `/api/v1/admin/stats/overview` yêu cầu `admin:overview`, `/api/v1/admin/audit-logs` yêu cầu `admin:audit_read`, `/api/v1/users/me/sessions` yêu cầu `session:manage_own`.

## 3. Chống leo thang đặc quyền & IDOR
- Payload `UpdateProfileRequest` (`PATCH /api/v1/users/me` và `/me/profile`) dùng Pydantic whitelist (`full_name`, `display_name`, `bio`, `website_url`, `avatar_media_id`, `cover_media_id`); không cho phép client tự truyền `role`, `status` hoặc `is_verified`.
- Các thao tác quản lý phiên (`DELETE /api/v1/users/me/sessions/{session_id}`), chỉnh sửa bài viết, quản lý tin nhắn đều đối chiếu ownership với `current_user.id`.
