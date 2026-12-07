# VYRO DATA RETENTION FRAMEWORK (Prompt 14)

## 1. Bảng Chính sách Lưu giữ (`data_retention_policies`)
Được khởi tạo tự động qua `DataLifecycleService.ensure_default_policies()` với 7 nhóm chính sách rõ ràng:

| Policy Key | Loại dữ liệu | Thời hạn | Legal Hold Exempt | Cơ chế dọn dẹp |
|---|---|---|---|---|
| `auth_sessions_revoked` | Phiên đăng nhập đã thu hồi | 30 ngày | Không | Xóa bản ghi quá hạn |
| `verification_tokens` | Token xác thực / khôi phục mật khẩu | 7 ngày | Không | Cleanup job xóa token quá hạn |
| `data_export_archives` | Gói dữ liệu xuất JSON Archive | 1 ngày (24h) | Không | Xóa file bucket & chuyển `EXPIRED` |
| `search_history` | Lịch sử tìm kiếm & click gợi ý | 180 ngày | Không | Xóa theo yêu cầu hoặc xóa tài khoản |
| `ai_chat_memory` | AI Studio Threads, Memory & Agents | 365 ngày | Không | `DELETE /users/me/ai-data` |
| `account_deletion_grace` | Yêu cầu xóa tài khoản chờ xử lý | 30 ngày | Không | Thực thi xóa đa phân hệ khi đến hạn |
| `trust_safety_audit_logs` | Nhật ký an toàn & kiểm toán riêng tư | 1825 ngày (5 năm) | Có | Giữ bất biến phục vụ tuân thủ pháp lý |

## 2. Cơ chế Thực thi Tự động
- **ARQ Background Tasks (`apps/api/src/workers/arq_worker.py`):**
  - `run_retention_cleanup_job`: Dọn export archives quá hạn, token xác thực quá hạn, email change requests quá hạn, và kích hoạt xóa cho các `AccountDeletionRequest` quá hạn ân hạn 30 ngày.
  - `run_account_deletion_job`: Thực thi xóa tài khoản bất đồng bộ theo `deletion_request_id`.
- **Admin Endpoints (`require_roles("ADMIN", "SUPER_ADMIN")`):**
  - `GET /api/v1/admin/retention/policies`
  - `POST /api/v1/admin/retention/cleanup`
  - `GET /api/v1/admin/privacy/audit-logs`
  - `POST /api/v1/admin/deletions/{id}/execute`
