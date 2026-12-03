# VYRO REPORTING SYSTEM

## 1. Đối tượng hỗ trợ báo cáo
- `USER`, `PROFILE`
- `POST`, `IMAGE`, `VIDEO`
- `COMMENT`
- `MESSAGE`, `CONVERSATION`
- `LIVESTREAM` (tích hợp sẵn target schema)

## 2. Danh mục báo cáo (16 nhóm chuẩn)
`SPAM`, `HARASSMENT`, `BULLYING`, `HATE_SPEECH`, `VIOLENCE`, `THREATS`, `SEXUAL_EXPLOITATION`, `CHILD_SAFETY`, `SCAM`, `FRAUD`, `IMPERSONATION`, `COPYRIGHT`, `MISINFORMATION`, `SELF_HARM`, `ILLEGAL_CONTENT`, `OTHER`.

## 3. Vòng đời & Quy trình xử lý
1. Người dùng gửi báo cáo qua `POST /api/v1/reports` (hoặc endpoint tương thích `/posts/{id}/report`, `/comments/{id}/report`, `/users/{id}/report`, `/messages/{id}/report`).
2. Hệ thống xác thực đối tượng tồn tại, chụp snapshot nội dung tại thời điểm báo cáo (`report_evidence`) với thời hạn lưu giữ 90 ngày.
3. Phát hiện trùng lặp:
   - Cùng người báo cáo gửi trùng báo cáo đang mở cho cùng `(target_type, target_id)` -> trả lỗi `409 DUPLICATE_REPORT`.
   - Người khác báo cáo cùng đối tượng -> tăng `duplicate_count` ở báo cáo gốc và tự động nâng `priority` lên `HIGH` khi `duplicate_count >= 3`.
4. Phân loại ưu tiên mặc định:
   - `CRITICAL`: `CHILD_SAFETY`, `SELF_HARM`, `SEXUAL_EXPLOITATION`.
   - `HIGH`: `THREATS`, `VIOLENCE`, `SCAM`, `FRAUD`, `ILLEGAL_CONTENT`.
   - `MEDIUM`: các nhóm còn lại.
5. Tự động tạo `moderation_tasks` trong hàng đợi và đồng bộ bản ghi `content_reports` tương thích ngược.
6. Bảo mật danh tính & bằng chứng:
   - API người dùng (`/reports/me`) và thông báo **không** trả `internal_notes`, `assigned_moderator_id` hay danh tính người báo cáo khác.
   - Truy cập `report_evidence` yêu cầu vừa có role `MODERATOR`/`ADMIN`/`SUPER_ADMIN`, vừa có chữ ký HMAC-SHA256 kèm thời hạn (`GET /api/v1/moderation/evidence/{id}?expires=...&token=...`).
