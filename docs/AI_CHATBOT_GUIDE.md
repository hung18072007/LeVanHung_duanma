# Hướng dẫn VYRO AI Chatbot (`/ai` & `/ai/chat`)

## 1. Trải nghiệm người dùng chính

- **Màn hình chào & Gợi ý nhanh**: Khi mở hội thoại mới, giao diện hiển thị 4 thẻ gợi ý thực tế (Ý tưởng Viral, Kịch bản 45s, Caption & Hashtag, Hỏi đáp quy trình VYRO).
- **Quản lý Hội thoại Sidebar & Mobile Drawer**:
  - Tạo hội thoại mới (`POST /api/v1/ai/conversations`)
  - Tìm kiếm theo tiêu đề (`GET /api/v1/ai/conversations?q=...`)
  - Lọc `Đang mở` (`ACTIVE`) và `Lưu trữ` (`ARCHIVED`)
  - Ghim (`is_pinned`), đổi tên (`title`), lưu trữ (`status`), và xóa (`DELETE`)
- **Streaming SSE thời gian thực**:
  - `POST /api/v1/ai/chat/stream` phát sự kiện `event: meta` -> `event: delta` -> `event: done` (hoặc `event: error`).
  - Hỗ trợ nút **Dừng phản hồi** bằng `AbortController.abort()` ngay trên trình duyệt.
- **Tương tác trên từng tin nhắn**:
  - User có thể **Chỉnh sửa & Gửi lại** (`PATCH /api/v1/ai/messages/{id}`) để AI tạo câu trả lời mới.
  - Phản hồi AI hỗ trợ **Sao chép**, **Tạo lại (`POST /api/v1/ai/messages/{id}/regenerate`)**, **Thử lại** khi lỗi mạng, cùng huy hiệu nguồn RAG trích dẫn.
- **Đa phương thức & Tài liệu đính kèm**:
  - Đính kèm ảnh/video thông qua Media Pipeline (`media_id`) hoặc đính kèm tệp `.txt`/`.md`/`.json`/`.csv`.
  - Khi người dùng gửi ảnh/video tới model không hỗ trợ Vision/Video hoặc chưa bật API key tương ứng, hệ thống phản hồi minh bạch thay vì tự bịa nội dung hình ảnh.
- **Markdown Renderer an toàn (`MarkdownMessage.tsx`)**:
  - Hiển thị tiêu đề (`#`–`###`), danh sách, bảng (`| ... |`), khối code có nút chép riêng (`CodeBlock`), in đậm và liên kết ngoài an toàn, không dùng HTML injection thô.
