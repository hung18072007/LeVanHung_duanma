# VYRO Frontend Routes Map

Tổng cộng **21 routes** trong `apps/web/src/app/`:

| Route | Tập tin | Chức năng & Kết nối API |
| :--- | :--- | :--- |
| `/` | `src/app/page.tsx` | Landing Page 9 section + Theme Toggle |
| `/login` | `src/app/login/page.tsx` | Đăng nhập email/username, Google OAuth |
| `/register` | `src/app/register/page.tsx` | Đăng ký & xác thực OTP email |
| `/feed` | `src/app/feed/page.tsx` | Bảng tin 4 tab (`Dành cho bạn`, `Đề xuất AI`, `Theo dõi`, `Thịnh hành`), Comments BottomSheet, Share Modal |
| `/explore` | `src/app/explore/page.tsx` | Khám phá lưới Responsive, lọc `ALL/VIDEO/IMAGE/TEXT` & `#hashtag` |
| `/search` | `src/app/search/page.tsx` | Tìm kiếm debounce 300ms, lịch sử cục bộ, từ khóa thịnh hành |
| `/create` | `src/app/create/page.tsx` | Tạo bài viết, Chunk Upload + Resume, AI Gợi ý Caption, nhãn `is_sponsored` |
| `/studio/camera` | `src/app/studio/camera/page.tsx` | WebRTC Camera (`getUserMedia`), bộ lọc màu, hẹn giờ, quay nhiều đoạn |
| `/studio/photo` | `src/app/studio/photo/page.tsx` | Photo Editor non-destructive Canvas + xuất ảnh sang `/create` |
| `/studio/video` | `src/app/studio/video/page.tsx` | Video Studio timeline nhiều track, mẫu dựng sẵn, lưu Project Graph |
| `/ai/chat` | `src/app/ai/chat/page.tsx` | AI Chatbot RAG với SSE Streaming & kiểm soát AI Memory |
| `/ai/studio` | `src/app/ai/studio/page.tsx` | Không gian 8 AI Agents & cổng xác nhận Human-in-the-Loop (HITL) |
| `/creator` | `src/app/creator/page.tsx` | Creator Hub: Analytics 7d/30d/90d, Ví Ledger, Rút tiền, Social Commerce |
| `/messages` | `src/app/messages/page.tsx` | Nhắn tin 1-1 & nhóm realtime qua WebSocket + idempotency |
| `/notifications` | `src/app/notifications/page.tsx` | Thông báo realtime, đánh dấu đã đọc, Web Push |
| `/profile` | `src/app/profile/page.tsx` | Hồ sơ cá nhân & tab nội dung |
| `/u/[username]` | `src/app/u/[username]/page.tsx` | Hồ sơ công khai người dùng khác, Follow/Block/Message |
| `/post/[id]` | `src/app/post/[id]/page.tsx` | Chi tiết bài đăng, bình luận 2 cấp, báo cáo & mua hàng qua Ví VYRO |
| `/settings` | `src/app/settings/page.tsx` | Cài đặt quyền riêng tư (`allow_ai_memory`, `allow_personalized_feed`, `who_can_message`) |
| `/admin` | `src/app/admin/page.tsx` | Admin Dashboard chia 4 tab: Kiểm duyệt, AI & Storage, Rút tiền & Cấu hình, Audit Logs |
