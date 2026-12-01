# ACCEPTANCE CRITERIA — VYRO SOCIAL ECOSYSTEM

Tài liệu này quy định các tiêu chí nghiệm thu bắt buộc (**Definition of Done**) cho từng phân hệ chức năng và phi chức năng trước khi phát hành ra môi trường Production.

---

## 1. Tiêu chí Nghiệm thu Chức năng theo Phân hệ

### 1.1. Người dùng & Định danh (`users_auth`)
- [ ] **Đăng ký & Xác thực:** User đăng ký hợp lệ nhận được email OTP/link trong vòng ≤ 10 giây; OTP hết hạn sau đúng 15 phút và không tái sử dụng được lần 2.
- [ ] **Đăng nhập & Google OAuth:** Đăng nhập bằng email/username đúng mật khẩu thành công; Google OAuth PKCE hoàn tất tạo/liên kết tài khoản trong 1 luồng không lỗi CORS/state.
- [ ] **Session Rotation:** Khi Refresh Token đã dùng bị gửi lại (reuse attack), toàn bộ phiên trong `token_family_id` bị thu hồi ngay lập tức và trả mã `401`.
- [ ] **Quan hệ Xã hội & Chặn:** Khi A chặn B, A và B không nhìn thấy hồ sơ, bài đăng, bình luận của nhau ở Feed/Search/Detail và không thể gửi tin nhắn; quan hệ Follow hai chiều bị gỡ bỏ tự động.
- [ ] **Quyền riêng tư & Xóa tài khoản:** Tài khoản riêng tư yêu cầu duyệt mới xem được bài viết; tài khoản sau khi yêu cầu xóa bị vô hiệu hóa ngay lập tức và ẩn danh hóa hoàn toàn sau đúng 30 ngày ân hạn.

### 1.2. Social Feed & Tìm kiếm (`social_feed`)
- [ ] **Feed Đa định dạng:** Feed "Dành cho bạn" và "Đang theo dõi" hiển thị đúng cả Video ngắn, Carousel ảnh (tối đa 10 ảnh) và Bài viết văn bản; không lặp lại bài đã xem trong phiên hiện tại.
- [ ] **Trình phát Video dọc:** Vuốt/bấm chuyển video snap mượt; video trong viewport ≥ 60% tự động phát, ra khỏi viewport tự dừng; chỉ phát âm thanh của 1 video duy nhất tại một thời điểm.
- [ ] **Tương tác Idempotent:** Nhấn Like/Bookmark nhanh liên tục không làm sai lệch bộ đếm (`likes_count`, `bookmarks_count`).
- [ ] **Bình luận 2 cấp:** Hỗ trợ bình luận gốc, trả lời (reply), ghim bình luận (chỉ tác giả bài viết), và tự động chặn bình luận nếu tác giả tắt `allow_comments` hoặc cài đặt `who_can_comment`.
- [ ] **Tìm kiếm & Lịch sử xem:** Tìm kiếm theo từ khóa tiếng Việt có dấu/không dấu trả kết quả chính xác cho User, Post và `#Hashtag`; mỗi video xem được ghi nhận vào Lịch sử xem và cho phép xóa lịch sử.

### 1.3. Camera (`studio_camera`)
- [ ] **Điều khiển phần cứng:** Chuyển Camera trước/sau, bật/tắt Flash (hoặc Screen-flash trên camera trước), Zoom, Hẹn giờ (3s/10s), Tỷ lệ khung hình (`9:16`, `3:4`, `1:1`, `16:9`) hoạt động đúng trên Chrome Android và Safari iOS.
- [ ] **Quay nhiều đoạn & Bộ lọc:** Quay tối đa nhiều phân đoạn không vượt quá 180 giây; áp dụng bộ lọc màu/làm đẹp realtime ở tốc độ ≥ 24fps; lưu bản nháp vào IndexedDB không mất dữ liệu khi tải lại trang.
- [ ] **Hiệu ứng AR (Progressive):** Thiết bị hỗ trợ WebGL2 + WASM tải được hiệu ứng AR; thiết bị không hỗ trợ tự ẩn tính năng AR mượt mà mà không gây crash trang.

### 1.4. Photo Editor (`studio_photo`)
- [ ] **Công cụ chỉnh sửa:** Cắt, xoay, độ sáng, tương phản, bão hòa, filter màu, blur, chèn sticker, văn bản và khung ảnh đều cập nhật trực tiếp trên Canvas với độ trễ < 50ms.
- [ ] **Xuất ảnh chất lượng cao:** Ảnh xuất ra đạt định dạng WebP/JPEG sắc nét, giữ đúng kích thước đã crop, tự động đưa sang màn hình `/create` để upload.

### 1.5. Video Editor (`studio_video`)
- [ ] **Timeline & Cắt ghép:** Hỗ trợ thêm nhiều clip, cắt (trim), chia đôi (split), ghép nối, sắp xếp lại thứ tự, chỉnh tốc độ (`0.25x–4x`), thêm nhạc nền, chỉnh âm lượng độc lập và tách âm thanh.
- [ ] **Lớp phụ & Mẫu dựng sẵn:** Chèn được văn bản, sticker theo mốc thời gian, chuyển cảnh giữa clip, phụ đề và tải được Video Template (điền clip vào slot).
- [ ] **Hybrid Export & Lưu nháp:** Lưu/mở lại dự án từ `timeline_json` không mất dữ liệu; xuất video thành công qua Client WebCodecs hoặc Server Render Worker với độ lệch đồng bộ âm thanh-hình ảnh < 50ms.

### 1.6. Upload Media & Xử lý Video (`media_pipeline`)
- [ ] **Giới hạn cấu hình động:** Từ chối ngay file vượt cấu hình mặc định (Video > 250MB, > 180s, > 1080p; Ảnh > 20MB, > 10 ảnh/bài) hoặc sai định dạng (`MP4, MOV, WebM` / `JPG, PNG, WEBP`) với mã lỗi rõ ràng.
- [ ] **Chunk & Resume Upload:** Upload file 250MB bị ngắt mạng ở mức 60%, khi có mạng lại gọi `/resume` tiếp tục upload 40% còn lại thành công mà không gửi lại phần cũ.
- [ ] **Kiểm tra bảo mật File:** Đổi đuôi file `.exe` hoặc `.html` thành `.mp4` hoặc `.jpg` bị Worker phát hiện qua Magic Bytes/`ffprobe`, từ chối (`FAILED`) và xóa khỏi Quarantine Bucket.
- [ ] **FFmpeg Transcode & EXIF:** Video sau xử lý phát được HLS đa độ phân giải (`1080p/720p/480p`) qua CDN kèm Thumbnail; ảnh sau xử lý bị xóa 100% metadata EXIF/GPS.
- [ ] **Dọn rác & Chống Spam:** File upload bỏ dở quá 24h tự động bị xóa; vượt quota upload/ngày trả mã `429`.

### 1.7. AI Chatbot & AI Agent (`ai_studio`)
- [ ] **Chatbot & RAG:** Trả lời chính xác câu hỏi hướng dẫn sử dụng app từ `ai_knowledge_docs`; tạo được caption, hashtag, ý tưởng video, phân tích nội dung dưới dạng SSE stream.
- [ ] **Quyền riêng tư AI:** Khi user tắt `allow_ai_memory`, hệ thống không lưu ngữ cảnh dài hạn; thông tin PII (email/SĐT) được che trước khi gửi LLM ngoài.
- [ ] **8 AI Agents & HITL Gate:** Tất cả 8 Agent thực thi đúng phạm vi tool được cấp; **100% hành động nhạy cảm** (`PUBLISH_POST`, `DELETE_POST`, `SEND_MESSAGE`) bắt buộc dừng ở `ai_pending_actions` và chỉ chạy sau khi user bấm xác nhận trên UI (tuyệt đối không tự chạy ngầm).

### 1.8. Nhắn tin Realtime & Thông báo (`messaging`, `notifications`)
- [ ] **Chat 1-1 & Nhóm:** Gửi/nhận tin nhắn văn bản, ảnh, video, file đính kèm và bài viết chia sẻ với độ trễ hiển thị < 300ms khi hai người cùng online.
- [ ] **Trạng thái & Đọc:** Hiển thị chính xác trạng thái Online, Đang nhập và Đã xem; tin nhắn gửi khi rớt mạng không bị trùng lặp (`client_msg_id` idempotency).
- [ ] **An toàn & Thông báo:** Tuân thủ cài đặt `who_can_message` và danh sách Block; nhận được thông báo realtime trên app và Web Push khi đóng tab.

### 1.9. Creator Economy & Admin Dashboard (`creator_economy`, `admin_panel`)
- [ ] **Creator Dashboard:** Số liệu lượt xem, tương tác, follower tăng trưởng trên biểu đồ khớp với dữ liệu tổng hợp từ `watch_events` và `posts`.
- [ ] **Ví & Sổ cái:** Mọi biến động số dư đều ghi vào `wallet_ledger_entries` có `idempotency_key`; kiểm thử đồng thời không xảy ra âm số dư hoặc mất tiền.
- [ ] **Admin Dashboard:** Thực hiện được khóa/cấm user, gỡ bài/comment, xử lý hàng đợi báo cáo, bật/tắt AI Kill-switch, đổi `system_configs` (áp dụng ngay sau ≤ 60s), xem dung lượng Storage và tra cứu đầy đủ `audit_logs`.

---

## 2. Tiêu chí Phi chức năng (Non-Functional Acceptance SLAs)

| Hạng mục | Chỉ tiêu đo lường | Ngưỡng đạt (Pass Criteria) |
| :--- | :--- | :--- |
| **API Latency** | Đọc Feed / Profile / Search | P95 < 200ms, P99 < 500ms dưới tải 200 req/s |
| **Video Startup** | Time-to-First-Frame (TTFF) qua CDN trên mạng 4G | < 800ms cho segment đầu tiên |
| **FFmpeg Processing** | Thời gian transcode video 1080p dài 60 giây | ≤ 45 giây trên node worker tiêu chuẩn |
| **WebSocket Delivery** | Thời gian truyền tin nhắn giữa 2 client qua Redis Pub/Sub | P95 < 250ms |
| **Availability** | Thời gian hoạt động (Uptime) | ≥ 99.5% (Giai đoạn Beta/MVP) -> ≥ 99.9% (Production) |
| **PWA Lighthouse** | Điểm Performance / Accessibility / Best Practices / PWA | ≥ 90 / ≥ 90 / ≥ 95 / Pass |
| **Security Scan** | Kiểm thử xâm nhập cơ bản & Quét dependency | 0 lỗ hổng Critical/High chưa xử lý |
| **Backup & Restore** | Diễn tập khôi phục CSDL từ bản backup trên R2 | Phục hồi toàn vẹn 100% bảng trong ≤ 30 phút |
