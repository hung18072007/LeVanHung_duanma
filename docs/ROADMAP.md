# PRODUCT & ENGINEERING ROADMAP — VYRO SOCIAL ECOSYSTEM

**Nguyên tắc triển khai:** Chia thành 7 giai đoạn độc lập (Phase 0 → Phase 6). Mỗi giai đoạn phải đóng gói hoàn chỉnh, chạy thực tế trên dữ liệu thật (không dùng mock data ở sản phẩm), đạt điều kiện nghiệm thu mới được chuyển sang giai đoạn kế tiếp. **MVP có thể dùng thật hoàn chỉnh ngay sau Phase 2 (hoặc Phase 1 cho social cốt lõi).**

---

## Tổng quan Lộ trình (Timeline Tham chiếu cho Đội ngũ 3–5 Kỹ sư)

```mermaid
flowchart LR
    P0["Phase 0<br/>Nền tảng & DevOps<br/>(2 tuần)"] --> P1["Phase 1<br/>MVP Core Social & Media Pipeline<br/>(4 tuần)"]
    P1 --> P2["Phase 2<br/>Camera, Photo & Video Editor<br/>(4 tuần)"]
    P2 --> P3["Phase 3<br/>Messaging & Notifications<br/>(3 tuần)"]
    P3 --> P4["Phase 4<br/>AI Chatbot & AI Agents<br/>(4 tuần)"]
    P4 --> P5["Phase 5<br/>Creator Economy & Admin Pro<br/>(3 tuần)"]
    P5 --> P6["Phase 6<br/>Scale, ML RecSys & Commerce<br/>(Liên tục)"]
```

---

## Phase 0: Nền tảng Hạ tầng, Modular Monolith & Design System (2 tuần)
- **Mục tiêu:** Thiết lập bộ khung dự án sạch, chạy được CI/CD tự động, CSDL PostgreSQL + Redis + MinIO/R2 và hệ thống Design Tokens *Obsidian Studio*.
- **Chức năng:** Khung ứng dụng FastAPI Modular Monolith, khung Next.js PWA App Router, cơ chế Alembic migration, logging/healthcheck, cấu hình động (`system_configs`).
- **Công nghệ:** Docker, Docker Compose, Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic, PostgreSQL 16 (`pg_trgm`, `pgvector`), Redis 7, MinIO (local) / Cloudflare R2, Next.js + Tailwind CSS + Framer Motion, GitHub Actions.
- **Công việc cụ thể:**
  1. Khởi tạo Monorepo (`apps/web`, `apps/api`, `infra/docker`).
  2. Thiết lập Schema lõi `system_configs`, `audit_logs` và các module boundaries.
  3. Cấu hình GitHub Actions (Lint, Typecheck, Test, Docker Build).
  4. Xây dựng UI Component Library cơ bản (Button, Input, Modal, Bottom Sheet, Adaptive Shell).
- **Đầu ra (Deliverables):** Môi trường `docker compose up` chạy thông suốt toàn stack; Landing Page tĩnh và Health endpoints `/health/live`, `/health/ready` hoạt động trên Staging.
- **Điều kiện nghiệm thu:** 100% pipeline CI xanh; deploy tự động lên Staging thành công; migration chạy tiến/lùi (upgrade/downgrade) không lỗi.
- **Các rủi ro:** Cấu hình CORS/Cookie `HttpOnly` giữa subdomain web và API gặp lỗi trên Safari/iOS -> Giải pháp: dùng chung root domain (`vyro.social` & `api.vyro.social`) ngay từ đầu.
- **Phụ thuộc:** Không (Giai đoạn khởi đầu).

---

## Phase 1: MVP Core Social, Upload Video Pipeline & Basic Admin (4 tuần)
- **Mục tiêu:** Hoàn thành **MVP Social chạy thật**: người dùng có thể đăng ký/đăng nhập, đăng video/ảnh/chữ ổn định (chunk upload + FFmpeg HLS), lướt Feed dọc mượt mà và Admin kiểm duyệt được.
- **Chức năng:**
  - Auth đầy đủ (Email/Pass, Verify Email, Forgot Pass, Google OAuth, JWT Rotation, Profile, Follow, Block, Report).
  - Chunk/Resume Upload + Magic Bytes + `ffprobe` + FFmpeg Transcoding (HLS 1080p/720p/480p + Thumbnail) + CDN + Anti-spam.
  - Social Feed (For You heuristic, Following, Vertical Video Player, Carousel ảnh ≤ 10, Text post, Like, Comment/Reply 2 cấp, Bookmark, Share, Hashtag, Search FTS, Watch History).
  - Admin MVP (Quản lý User, Gỡ bài, Hàng đợi Report, Đổi giới hạn upload, Audit Log).
- **Công nghệ:** FastAPI `users_auth`, `media_pipeline`, `social_feed`, `admin_panel`; ARQ + FFmpeg; `hls.js`; Cloudflare R2 + CDN.
- **Công việc cụ thể:**
  1. Triển khai Auth + Google OAuth + Session Rotation + Privacy cơ bản.
  2. Xây dựng Multipart Upload API + Media Worker (FFmpeg HLS, EXIF strip, Cleanup job).
  3. Xây dựng Feed For You (Velocity scoring), Following, Vertical Snap Player và Comments/Search.
  4. Hoàn thiện các màn hình: Login, Register, Home/Following Feed, Explore, Search, Video Detail, Create Post, Profile, Settings cơ bản, Admin MVP.
- **Đầu ra:** Ứng dụng PWA phát hành Beta kín (Closed Beta) phục vụ người dùng thật tải video lên tới 250MB/3 phút và xem mượt trên 4G.
- **Điều kiện nghiệm thu:** Upload 250MB ngắt mạng giữa chừng nối lại thành công 100%; video phát `< 1s` TTFF qua CDN; kiểm thử bảo mật không có lỗi IDOR/XSS/File Spoofing.
- **Rủi ro:** Tốn CPU khi nhiều người upload video cùng lúc -> Giải pháp: giới hạn concurrency FFmpeg worker (`max_jobs=2` mỗi 4 vCPU) + hàng đợi Redis hiển thị rõ tiến độ cho user.
- **Phụ thuộc:** Phase 0.

---

## Phase 2: Creative Studio — Camera, Photo Editor & Video Editor (4 tuần)
- **Mục tiêu:** Biến VYRO từ nơi xem/đăng thành nền tảng sáng tạo nội dung hoàn chỉnh (CapCut + Instagram Camera thu gọn ngay trong trình duyệt/PWA).
- **Chức năng:**
  - Camera: Trước/Sau, Flash/Screen-flash, Zoom, Hẹn giờ, Tỷ lệ khung hình, Quay nhiều đoạn, Bộ lọc màu & Làm đẹp WebGL realtime, Lưu bản nháp IndexedDB.
  - Photo Editor: Cắt, Xoay, Sáng/Tương phản/Bão hòa, Filter, Blur, Sticker, Chữ, Khung ảnh, Xuất chất lượng cao.
  - Video Editor: Timeline nhiều clip, Cắt/Ghép, Thêm nhạc, Chỉnh âm lượng, Tách âm thanh, Chèn chữ/Sticker theo thời gian, Transition, Filter, Tốc độ/Slow-mo, Lưu bản nháp Project Graph JSON, Hybrid Export (WebCodecs/FFmpeg.wasm + Server Render fallback).
- **Công nghệ:** WebRTC `getUserMedia`, WebGL2, `OffscreenCanvas`, IndexedDB/OPFS, WebCodecs / `ffmpeg.wasm`, Server FFmpeg `filter_complex` Compiler.
- **Công việc cụ thể:**
  1. Xây dựng Camera WebRTC + WebGL Filter pipeline + Multi-segment recorder.
  2. Xây dựng Photo Editor non-destructive engine + OffscreenCanvas exporter.
  3. Thiết kế schema `editor_projects` (Project Graph JSON) + Giao diện Timeline Video Editor + Server Render worker cho tác vụ nặng.
- **Đầu ra:** Bộ 3 màn hình `/studio/camera`, `/studio/photo`, `/studio/video` kết nối liền mạch tới `/create`.
- **Điều kiện nghiệm thu:** Quay/sửa ảnh/cắt ghép 3 đoạn video + nhạc nền và xuất thành công trên cả Chrome Android và Safari iOS (iOS 16+) không bị sập tab trình duyệt.
- **Rủi ro:** Safari iOS giới hạn RAM WebAssembly (`ffmpeg.wasm`) -> Giải pháp: ép Safari/thiết bị RAM thấp dùng Server Render (`POST /studio/projects/{id}/render`) thay vì chạy `ffmpeg.wasm` trên trình duyệt.
- **Phụ thuộc:** Phase 1 (`media_pipeline` & `editor_projects`).

---

## Phase 3: Nhắn tin Realtime & Hệ thống Thông báo (3 tuần)
- **Mục tiêu:** Giữ chân người dùng thông qua kết nối cộng đồng thời gian thực (Chat 1-1, Nhóm, Chia sẻ video vào chat, Thông báo đẩy).
- **Chức năng:** Chat 1-1 & Nhóm (≤ 100 người), Gửi Ảnh/Video/File/Bài viết VYRO, Đang nhập (`typing`), Online status, Đã xem (`read_receipt`), Thông báo WebSocket + Web Push, Chặn & Báo cáo trong chat.
- **Công nghệ:** FastAPI WebSocket Gateway, Redis Pub/Sub & Presence TTL, Web Push API (VAPID) / Service Worker.
- **Công việc cụ thể:**
  1. Xây dựng WebSocket Gateway + `ws-ticket` auth + Redis Pub/Sub fan-out.
  2. Triển khai bảng `conversations`, `messages`, `notifications` và quy tắc quyền riêng tư `who_can_message`.
  3. Hoàn thiện màn hình `/messages` và `/notifications` + Service Worker Push Notification.
- **Đầu ra:** Hệ thống nhắn tin và thông báo realtime độ trễ dưới 300ms.
- **Điều kiện nghiệm thu:** Test tải 1.000 kết nối WebSocket đồng thời ổn định; không mất tin nhắn khi rớt mạng tạm thời (`client_msg_id` idempotency + sync bù).
- **Rủi ro:** Kết nối WebSocket bị ngắt liên tục trên mạng di động chuyển trạm -> Giải pháp: cơ chế Exponential Reconnect + Heartbeat 25s + tự động fetch tin nhắn từ `last_message_id`.
- **Phụ thuộc:** Phase 1 (Users, Block, Media Pipeline).

---

## Phase 4: AI Chatbot & Hệ thống AI Agent Modular (4 tuần)
- **Mục tiêu:** Tích hợp trí tuệ nhân tạo hỗ trợ sáng tạo, hướng dẫn sử dụng và vận hành thông minh với chi phí kiểm soát chặt và an toàn tuyệt đối.
- **Chức năng:**
  - LLM Provider Abstraction Layer + `pgvector` RAG cho tài liệu hướng dẫn app.
  - AI Chatbot (`/ai/chat`): hỏi đáp, viết caption, hashtag, ý tưởng video, phân tích bài nháp, quản lý bộ nhớ theo quyền riêng tư.
  - 8 AI Agents (`/ai/studio`): Content, Video, Caption, Hashtag, Creator, Analytics, Support, Moderation.
  - Cổng xác nhận **Human-in-the-Loop (HITL)** (`ai_pending_actions`) + Quota/Token Metering + Admin AI Kill-switch.
  - Nâng cấp Video Editor Phase 2: Phụ đề AI (ASR) & Video Templates + Hiệu ứng AR (MediaPipe) theo khả năng thiết bị.
- **Công nghệ:** LLM Gateway (Gemini Flash / OpenAI / Anthropic), `pgvector`, SSE Streaming, Tool Calling Registry.
- **Công việc cụ thể:**
  1. Xây dựng `ai_core` (LLM Abstraction, PII Scrubber, Token Quota Redis, Vector Indexer).
  2. Triển khai AI Chatbot RAG + Streaming UI.
  3. Triển khai 8 Agent với Tool Allowlist chặt chẽ + luồng xác nhận 2 bước HITL.
  4. Triển khai Moderation Agent chạy ngầm gắn cờ bài đăng/báo cáo mới.
- **Đầu ra:** `/ai/chat`, `/ai/studio`, nút gợi ý AI tích hợp trong `/create` và `/studio/video`.
- **Điều kiện nghiệm thu:** 100% hành động nhạy cảm (`publish/delete/send`) bị chặn nếu chưa qua bước xác nhận HITL; test Prompt Injection không thể truy xuất dữ liệu user khác; chi phí token được ghi nhận chính xác vào `ai_usage_logs`.
- **Rủi ro:** Chi phí LLM tăng đột biến nếu user spam -> Giải pháp: Redis rate limit theo tier + cache prompt phổ biến + dùng model nhỏ cho Caption/Hashtag.
- **Phụ thuộc:** Phase 1, Phase 2, Phase 3.

---

## Phase 5: Kinh tế Sáng tạo (Creator Economy) & Quản trị Nâng cao (3 tuần)
- **Mục tiêu:** Trao công cụ dữ liệu và kiếm tiền cho Creator, giúp giữ chân nhà sáng tạo chuyên nghiệp và tạo doanh thu cho nền tảng.
- **Chức năng:**
  - Creator Dashboard (`/creator`): Thống kê lượt xem, giờ xem, tương tác, follower theo ngày (`creator_daily_stats` rollup worker).
  - Chương trình kiếm tiền, Ví Creator & Sổ cái bất biến (`wallet_ledger_entries`).
  - Quà tặng ảo (Virtual Gifts), Đăng ký hội viên (Creator Subscriptions), gắn nhãn Tài trợ (`is_sponsored`).
  - Admin Dashboard đầy đủ: Thống kê chi phí AI, Quản lý Storage & dọn file mồ côi, Quản lý giao dịch/rút tiền Creator.
- **Công nghệ:** Cron Rollup Jobs (ARQ), Payment Gateway Webhook Abstraction (VNPay/MoMo/Stripe), Ledger Transaction Locking.
- **Công việc cụ thể:**
  1. Xây dựng Worker tổng hợp `watch_events` sang `creator_daily_stats` hàng giờ/hàng ngày.
  2. Xây dựng Wallet Ledger với `SELECT ... FOR UPDATE` và `idempotency_key`.
  3. Hoàn thiện màn hình `/creator` và các tab nâng cao của `/admin`.
- **Đầu ra:** Creator xem được phân tích chi tiết và kích hoạt nhận quà tặng/hội viên.
- **Điều kiện nghiệm thu:** Kiểm thử đồng thời (Concurrency test) 100 giao dịch tặng quà cùng lúc không lệch 1 đồng số dư ví; dữ liệu dashboard khớp với sự kiện thực tế.
- **Rủi ro:** Gian lận buff view ảo để trục lợi doanh thu -> Giải pháp: bộ lọc View hợp lệ (chống trùng IP/device trong cửa sổ thời gian, yêu cầu thời gian xem tối thiểu ≥ 3 giây) trước khi cộng vào doanh thu.
- **Phụ thuộc:** Phase 1, Phase 4 (Analytics Agent dùng chung dữ liệu `creator_daily_stats`).

---

## Phase 6: Mở rộng Quy mô, Recommendation ML & Social Commerce (Liên tục)
- **Mục tiêu:** Chuyển hóa thành hệ sinh thái thương mại xã hội lớn khi lượng người dùng vượt 100.000 MAU.
- **Chức năng:**
  - Recommendation Stage 2 & 3: Embedding nội dung + Vector Retrieval (`pgvector` -> Qdrant/Milvus) + Two-Tower Ranking trên sự kiện thực.
  - Social Commerce hoàn chỉnh: Kích hoạt bảng `commerce_products` & `post_product_tags` đã chờ sẵn -> Cửa hàng của Creator, Gắn giỏ hàng trên video ngắn, Affiliate tracking, Thanh toán đơn hàng.
  - Video Editor NLE đa lớp nâng cao (Keyframe animation, Chroma key) & Tách `media_pipeline` / `messaging` thành dịch vụ độc lập nếu chạm ngưỡng tải.
- **Phụ thuộc:** Phase 1–5.
