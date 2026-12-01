# MODULE BREAKDOWN — VYRO SOCIAL ECOSYSTEM

Tài liệu này phân rã toàn bộ hệ thống VYRO theo kiến trúc **Modular Monolith** (Backend) và **Feature-Sliced App Architecture** (Frontend) để đội ngũ lập trình triển khai song song mà không giẫm chân lên nhau, đồng thời đảm bảo tách được thành Microservices trong tương lai.

---

## 1. Cấu trúc Phân rã Backend (`apps/api`)

### 1.1. Quy tắc Biên giới Module (Strict Boundary Rules)
1. Mỗi module nằm trong một package riêng dưới `src/modules/<module_name>/` gồm 4 lớp: `router.py` (HTTP/WS) -> `service.py` (Use cases) -> `repository.py` (SQLAlchemy) & `schemas.py` (Pydantic).
2. **Cấm truy cập chéo Repository/ORM Model:** Module `social_feed` tuyệt đối không import ORM model của `media_pipeline` để query thẳng, mà phải gọi qua `media_pipeline.facade.MediaFacade` hoặc nhận Domain Event.
3. **Giao tiếp nội bộ:**
   - **Đồng bộ (Cùng transaction hoặc đọc nhanh):** Gọi qua `Facade` Interface chuẩn Python (dễ thay bằng gRPC/HTTP client khi tách service).
   - **Bất đồng bộ (Tách rời coupling):** Phát sự kiện qua `core/event_bus.py` (In-process cho tác vụ nhẹ / Redis Streams cho tác vụ nền).

### 1.2. Ma trận Chi tiết 10 Module Backend

| # | Tên Module | Trách nhiệm cốt lõi | Bảng sở hữu (DB Ownership) | Sự kiện phát ra (Events Published) | Sự kiện lắng nghe (Consumed) | Ngưỡng tách Service tương lai |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | `core_shared` | Config động, JWT/Crypto, Redis, DB session, Rate limiter, Event Bus, Audit middleware | `system_configs`, `audit_logs` | — | — | Giữ làm thư viện dùng chung |
| 2 | `users_auth` | Đăng ký, Đăng nhập, OAuth, Session Rotation, Profile, Follow, Block, Privacy, Xóa tài khoản | `users`, `user_profiles`, `user_privacy_settings`, `oauth_accounts`, `auth_sessions`, `verification_tokens`, `user_follows`, `user_blocks` | `user.registered`, `user.followed`, `user.blocked`, `user.deleted` | `post.published`, `post.liked` (cập nhật counter profile) | > 500K MAU (Auth/Identity Service) |
| 3 | `media_pipeline` | Chunk/Resume Upload, Presigned URLs, Magic bytes, `ffprobe`, FFmpeg HLS/MP4/WebP, Cleanup rác, Anti-spam | `media_assets`, `media_upload_parts` | `media.ready`, `media.failed`, `media.deleted` | `studio.render_requested`, `user.deleted` | **Tách đầu tiên** khi CPU transcoding > 70% |
| 4 | `studio` | Quản lý Project Graph JSON (Camera Draft, Photo Edit, Video NLE Timeline), Video Templates, gửi lệnh Server Render | `editor_projects`, `video_templates` | `studio.render_requested` | `media.ready` (gắn `rendered_media_id`) | Đi kèm `media_pipeline` |
| 5 | `social_feed` | Feed For You/Following, Đăng bài (Video/Ảnh/Text), Like, Bookmark, Share, Comment/Reply, Hashtag, Search FTS, Watch History | `posts`, `post_media`, `post_likes`, `post_bookmarks`, `comments`, `comment_likes`, `hashtags`, `post_hashtags`, `watch_events` | `post.published`, `post.liked`, `post.commented`, `post.viewed` | `user.blocked` (invalidate cache), `moderation.post_removed` | Tách riêng `Feed/RecSys Service` khi > 200K DAU |
| 6 | `messaging` | Chat 1-1 & Nhóm, Tin nhắn Media/File/Post Share, Read Receipts, Typing, Online Presence, WebSocket Gateway | `conversations`, `conversation_members`, `messages`, `message_attachments` | `message.sent` | `user.blocked`, `ai.action_confirmed(SEND_MESSAGE)` | Tách `Realtime Gateway` khi > 20K concurrent WS |
| 7 | `notifications` | Lưu hộp thư thông báo, Tổng hợp chống spam thông báo, Đẩy WebSocket & Web Push (VAPID/FCM) | `notifications` | — | `user.followed`, `post.liked`, `post.commented`, `media.ready`, `message.sent`, `report.resolved` | Tách thành `Notification Worker` |
| 8 | `ai_studio` | LLM Provider Abstraction, RAG Chatbot (`pgvector`), 8 Modular Agents, PII Scrubber, Quota Metering, HITL Pending Actions Gate | `ai_threads`, `ai_messages`, `ai_pending_actions`, `ai_knowledge_docs`, `ai_usage_logs` | `ai.action_confirmed`, `ai.moderation_flagged` | `post.published` (chạy Moderation Agent), `report.created` | Tách thành `AI Service` khi lưu lượng Agent cao |
| 9 | `creator_economy` | Rollup số liệu hàng ngày, Creator Dashboard, Ví & Sổ cái Ledger, Quà tặng, Hội viên, Social Commerce Hooks | `creator_daily_stats`, `creator_wallets`, `wallet_ledger_entries`, `creator_subscriptions`, `commerce_products`, `post_product_tags` | `wallet.credited`, `subscription.activated` | `post.viewed`, `post.liked`, `user.followed` | Tách `Billing/Commerce Service` ở Phase 6 |
| 10 | `admin_panel` | Quản lý User/Post/Comment, Hàng đợi Report, Điều khiển AI Kill-switch, Storage Cleanup, Configs, Audit Logs | `content_reports` (+ đọc qua Facade các module khác) | `moderation.post_removed`, `user.suspended` | `ai.moderation_flagged` | Giữ trong Monolith hoặc tách Internal Portal |

---

## 2. Cấu trúc Phân rã Frontend (`apps/web` — Next.js App Router)

Chia theo mô hình **App Shell + Feature Modules** để tách biệt code nặng của Studio (WebGL, FFmpeg.wasm, Canvas) bằng Dynamic Import (`next/dynamic`), đảm bảo trang Feed tải ban đầu nhẹ (< 150KB JS gzipped):

| Nhóm Module Frontend | Đường dẫn Route | Thành phần Kỹ thuật Cốt lõi | Chiến lược Tối ưu Hiệu năng |
| :--- | :--- | :--- | :--- |
| `shared/ui` & `shell` | Layout gốc | Design Tokens, Adaptive Sidebar/BottomBar, Toast, Modal, Offline Banner | Server Components cho vỏ tĩnh, Framer Motion `LazyMotion` |
| `features/auth` | `/login`, `/register`, `/oauth` | Form validation (Zod), Google PKCE flow, Silent Refresh Interceptor | Không bundle vào trang Guest Feed khi chưa cần |
| `features/feed` | `/feed`, `/explore`, `/search`, `/post/[id]` | Vertical Snap Scroller, `hls.js` Video Pool (tái sử dụng tối đa 3 thẻ `<video>` DOM), Optimistic Like/Bookmark, Watch Telemetry batcher | Virtualization + chỉ load `hls.js` ở client khi có video |
| `features/upload` | `/create` | Chunk Uploader Engine (SHA-256 Web Worker, 5MB chunk concurrency 3, Resume từ IndexedDB checkpoint) | Web Worker tính hash không làm đơ UI |
| `features/studio-camera` | `/studio/camera` | WebRTC Camera Controller, WebGL2 Color/Beauty Filter Pipeline, Multi-segment MediaRecorder, Device Capability Detector cho AR | **Lazy-load 100%** chỉ tải khi mở `/studio/camera` |
| `features/studio-photo` | `/studio/photo` | Non-destructive Photo State Store, Canvas Viewport (Pan/Zoom), OffscreenCanvas High-res Exporter | **Lazy-load 100%** + dùng WebGL/2D Canvas |
| `features/studio-video` | `/studio/video` | Multi-track Timeline UI, Waveform Visualizer, Project Graph JSON Store, Hybrid Exporter (WebCodecs / Server Render trigger) | **Lazy-load 100%**; tách `ffmpeg.wasm` tải on-demand từ CDN |
| `features/ai` | `/ai/chat`, `/ai/studio` | SSE Streaming Parser, Sanitized Markdown Renderer, Agent Card & HITL Confirmation Widget | Tái sử dụng widget nhỏ gọn trong `/create` và `/studio/video` |
| `features/messaging` | `/messages`, `/notifications` | Singleton WebSocket Client (Reconnect + Heartbeat), Presence Store, Unread Badge Sync | Service Worker Web Push handler |
| `features/profile-creator` | `/@[username]`, `/creator`, `/settings` | Profile Grid, Recharts/SVG nhẹ cho Creator Analytics, Privacy & Account Deletion Flow | SSR/ISR cho Profile công khai để tối ưu SEO |
| `features/admin` | `/admin/*` | Data Table phân trang, Moderation Previewer, JSON Config Editor, Audit Viewer | Code-split riêng chỉ tải khi user có role Admin/Mod |

---

## 3. Phân tách Tiến trình Thực thi (Runtime Topology)

Từ cùng một mã nguồn `apps/api`, hệ thống đóng gói 1 Docker Image duy nhất và chạy 3 vai trò độc lập:
1. **`vyro-api` (Web & WS Process):** Phục vụ REST API và WebSocket. Scale ngang (horizontal scale) theo số lượng request/kết nối.
2. **`vyro-media-worker` (CPU-Bound Process):** Chạy ARQ Worker chỉ lắng nghe queue `q:media`. Cài sẵn `ffmpeg`, `ffprobe`, `libmagic`. Khi video nhiều lên, chỉ cần nhân bản container này mà không ảnh hưởng API.
3. **`vyro-ai-worker` (IO-Bound & Cron Process):** Chạy ARQ Worker lắng nghe queue `q:ai` và `q:analytics` (Moderation chạy nền, Embedding indexer, Rollup `creator_daily_stats`, Cron dọn file Quarantine quá hạn và xóa tài khoản hết 30 ngày ân hạn).
