# VYRO PRIVACY POLICY & COMPLIANCE REQUIREMENTS (Prompt 14)

Tài liệu đối chiếu yêu cầu tuân thủ sản phẩm & pháp lý tương ứng với triển khai kỹ thuật thực tế trên hệ thống VYRO:

## 1. Quyền của Người dùng (Data Subject Rights)
- **Quyền truy cập & minh bạch:** Người dùng xem chính sách lưu giữ (`GET /users/me/retention-policies`), nhật ký kiểm toán quyền riêng tư (`GET /users/me/privacy-audit-logs`) và hoạt động bảo mật (`GET /users/me/security-events`).
- **Quyền mang dữ liệu (Data Portability):** Cung cấp tính năng xuất dữ liệu JSON có chọn lọc (`/settings/account/data`), đóng gói trong Private Bucket và tải bằng liên kết có chữ ký hết hạn sau 24 giờ.
- **Quyền được lãng quên (Right to Erasure):** Quy trình xóa tài khoản vĩnh viễn có xác thực lại + thời gian ân hạn 30 ngày + dọn sạch trên toàn bộ phân hệ (Auth, Feed, Media, Messaging, Search, AI Studio & AI Agents).
- **Quyền kiểm soát AI (AI Transparency & Opt-out):** Công tắc bật/tắt `allow_ai_memory` và `allow_personalized_feed` tại `/settings/privacy`, kèm nút xóa sạch toàn bộ dữ liệu AI (`DELETE /users/me/ai-data`).

## 2. Ngoại lệ Nghĩa vụ Pháp lý & An toàn Cộng đồng (Legal Hold & Safety)
- Khi tài khoản bị xóa vĩnh viễn, danh tính hiển thị và thông tin liên hệ cá nhân được ẩn danh/gỡ bỏ, nhưng các bản ghi `moderation_audit_logs`, `privacy_audit_logs`, `user_violations` và lịch sử xử lý vi phạm được giữ lại ở dạng bất biến theo chính sách `trust_safety_audit_logs` (`legal_hold_exempt=True`) để chống tái phạm, giải quyết tranh chấp và tuân thủ quy định pháp luật.

## 3. Bảo vệ Thông tin Nhạy cảm
- Không trả về dữ liệu bí mật (`password_hash`, `totp_secret_encrypted`, `recovery_codes`, `dev_otp_preview` ở production) trong bất kỳ API response hoặc gói Data Export nào.
- Ảnh tải lên được stripping EXIF/GPS tự động qua WebP transcoding trước khi phát hành.
