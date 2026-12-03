# VYRO MODERATOR & TRUST-SAFETY GUIDE

## 1. Phân quyền (RBAC)
- **`MODERATOR`**: Xem overview, hàng đợi báo cáo, hàng đợi AI/Rule, bằng chứng có chữ ký, tiếp nhận & gán báo cáo, thêm ghi chú nội bộ, cảnh báo/gỡ bài/hạn chế bình luận & tin nhắn/tạm khóa có thời hạn, xem và xử lý khiếu nại (ngoại trừ quyết định do chính mình ban hành), xử lý bản quyền.
- **`ADMIN` / `SUPER_ADMIN`**: Toàn quyền của `MODERATOR` cộng thêm quyền khóa/gỡ khóa vĩnh viễn tài khoản (`PERMANENT_SUSPENSION`), quản lý cấu hình hệ thống và đọc toàn bộ audit log hệ thống (`/admin/audit-logs`).

## 2. Quy chuẩn vận hành trên `/admin/moderation`
1. Tiếp nhận báo cáo (`PATCH /admin/reports/{id}/assign`) để tránh nhiều moderator xử lý trùng.
2. Kiểm tra snapshot bằng chứng (`GET /api/v1/admin/reports/{id}` -> `evidence`), tôn trọng ngữ cảnh giáo dục/tin tức/phản biện hợp pháp.
3. Ghi rõ `internal_note` (ẩn khỏi người dùng) và `note` quyết định (hiển thị tổng quát).
4. Không tiết lộ danh tính người báo cáo hoặc tài liệu nội bộ ra ngoài.
5. Nếu có phán quyết AI sai lệch, đánh dấu `FALSE_POSITIVE` hoặc `FALSE_NEGATIVE` trong tab **Hàng đợi AI/Rule**.
