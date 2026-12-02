# VYRO MESSAGING & NOTIFICATION SECURITY

## 1. Xác thực & Kiểm soát truy cập (Authorization)
- Mọi endpoint REST yêu cầu JWT hợp lệ qua `get_current_user`; WebSocket yêu cầu one-time ticket hoặc JWT Access Token hợp lệ kèm kiểm tra tài khoản `ACTIVE`.
- **Conversation Membership Enforcement:** Mọi thao tác đọc lịch sử, tìm kiếm, ghim, tải tệp đính kèm, gửi/sửa/thu hồi/reaction/báo cáo tin nhắn và gửi sự kiện `message:typing` đều kiểm tra bản ghi `conversation_members` (`left_at IS NULL`). Người ngoài nhận `403 NOT_CONVERSATION_MEMBER`.
- **Group Admin RBAC:** Chỉ `OWNER`/`ADMIN` mới được đổi tên, đổi ảnh nhóm, thêm/xóa thành viên; chỉ `OWNER` mới được chuyển quyền `OWNER` hoặc xóa `ADMIN`.
- **Chống giả mạo `sender_id`:** `sender_id` luôn lấy trực tiếp từ `current_user.id` phía server, không bao giờ đọc từ payload client.
- **Quyền riêng tư & Chặn (Block):** Kiểm tra `UsersFacade.can_message_user` khi tạo hội thoại/thêm thành viên và `is_blocked_pair` khi gửi tin nhắn 1-1.

## 2. Chống Spam, XSS & Bảo mật tệp đính kèm
- **Rate Limiting:** Áp dụng Sliding Window trên gửi tin nhắn (`MESSAGING_RATE_LIMIT_PER_MINUTE`, mặc định `40` tin/phút/user -> trả `429`) và tạo hội thoại (`25` lần/10 phút).
- **Chống XSS & Làm sạch đầu vào:** Backend dùng Pydantic validation + loại bỏ ký tự điều khiển nguy hiểm; Frontend render hoàn toàn bằng React text nodes (không dùng `dangerouslySetInnerHTML`).
- **Kiểm tra tệp & Media ACL:**
  - Toàn bộ ảnh, video, tin nhắn thoại (`AUDIO`) và tài liệu (`DOCUMENT`) đi qua `media_pipeline`.
  - Chặn extension nguy hiểm (`.exe`, `.bat`, `.sh`, `.html`, `.svg`, `.js`, ...), chặn header thực thi (`MZ`, `\x7fELF`, `<`, `#!`), kiểm tra magic bytes thực tế (`detect_magic_mime`).
  - Media đặt chế độ `PRIVATE` được `MediaPipelineService._can_access_private_media` xác thực chỉ cho chủ sở hữu hoặc thành viên active của hội thoại chứa tệp đính kèm đó truy cập.
- **Bảo vệ Log & Dữ liệu nhạy cảm:** Không log JWT access token, WS ticket hay nội dung tin nhắn cá nhân vào log hệ thống; Web Push mặc định không kèm nội dung tin nhắn nhạy cảm.
- **Trung thực về Mã hóa:** Hệ thống sử dụng HTTPS/WSS khi triển khai và mã hóa Web Push `aes128gcm`, **chưa** triển khai End-to-End Encryption (E2EE Signal/MLS) giữa các thiết bị người dùng nên không tuyên bố E2EE.
