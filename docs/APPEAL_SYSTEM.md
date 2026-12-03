# VYRO APPEAL SYSTEM & COPYRIGHT PROCESS

## 1. Quy trình khiếu nại quyết định kiểm duyệt (`appeals`, `appeal_reviews`)
1. Người dùng xem lịch sử vi phạm và quyền khiếu nại (`appeal_eligible = True`) tại `/safety/account-status`.
2. Gửi đơn qua `POST /api/v1/appeals` kèm lý do (`FALSE_POSITIVE`, `CONTEXT_MISUNDERSTOOD`, `EDUCATIONAL_OR_NEWS`, `AUTHORIZED_COPYRIGHT`, `ACCOUNT_COMPROMISED`, `OTHER`) và giải trình.
3. Kiểm tra độc lập tại `POST /api/v1/admin/appeals/{appeal_id}/decision`:
   - Người tự gửi khiếu nại không được duyệt (`CANNOT_REVIEW_OWN_APPEAL`).
   - `original_moderator_id == reviewer_id` bị chặn với `403 INDEPENDENT_REVIEWER_REQUIRED` (ngoại lệ duy nhất thuộc quyền `SUPER_ADMIN`).
4. Khi `decision == "APPROVED"`: tự động khôi phục nội dung (`moderation_status = APPROVED`, `deleted_at = None`), lật trạng thái `UserViolation.status = OVERTURNED`, gỡ `UserSuspension` đang hoạt động và khôi phục tài khoản `ACTIVE`.

## 2. Quy trình khiếu nại bản quyền (`copyright_complaints`)
- Tiếp nhận qua `POST /api/v1/copyright/complaints` kèm URL nội dung, tên tác phẩm, tuyên bố sở hữu.
- Không tự động xóa nội dung nếu chưa qua xác minh của kiểm duyệt viên (`PENDING` -> `UNDER_REVIEW` / `NEEDS_MORE_INFORMATION` -> `TAKEN_DOWN` / `DISMISSED` / `RESTORED`).
- Mọi thay đổi trạng thái được lưu vào `decision_history_json` và `moderation_audit_logs`.
