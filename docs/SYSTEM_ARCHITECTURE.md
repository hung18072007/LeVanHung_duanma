# SYSTEM ARCHITECTURE — VYRO SOCIAL ECOSYSTEM

**Phiên bản:** 1.0.0  
**Kiến trúc cốt lõi:** Modular Monolith (FastAPI) + Next.js PWA + Asynchronous Media/AI Workers  
**Triết lý:** Tối ưu chi phí khởi đầu (Single/Dual-Node Docker), ranh giới module nghiêm ngặt (Bounded Contexts), sẵn sàng tách Microservices khi lưu lượng vượt ngưỡng.

---

## 1. Quyết định Kiến trúc Cốt lõi: Tại sao là Modular Monolith?

### 1.1. Chống "Microservices quá sớm"
Trong giai đoạn 0–100.000 người dùng hoạt động hàng tháng (MAU), việc tách thành 10+ microservices độc lập gây ra:
- **Chi phí hạ tầng & vận hành tăng gấp 4–6 lần** (Service Mesh, API Gateway phức tạp, nhiều DB instance, Distributed Tracing).
- **Độ phức tạp giao dịch phân tán** (Saga/2PC cho Follow, Like, Wallet, Post Upload).
- **Tốc độ phát triển chậm** do phải đồng bộ contract qua nhiều repository.

### 1.2. Cách tiếp cận Modular Monolith của VYRO
Hệ thống Backend chạy trên **một codebase Python (FastAPI) duy nhất**, chia thành các **Domain Module độc lập** (`identity`, `social`, `media`, `messaging`, `ai`, `creator`, `commerce`, `admin`):
1. **Không truy vấn chéo bảng của module khác trực tiếp:** Module A muốn lấy dữ liệu từ Module B phải gọi qua **Public Service Interface** (Python internal facade) hoặc **Domain Event Bus** (In-process AsyncIO cho tác vụ nhanh / Redis Streams cho tác vụ bất đồng bộ).
2. **Tách biệt Process khi chạy (Deployment Topology):** Cùng 1 codebase nhưng khởi chạy thành 3 loại tiến trình nhẹ qua Docker Compose:
   - `vyro-api`: Xử lý REST API & WebSocket.
   - `vyro-media-worker`: Chạy FFmpeg transcoding, xử lý ảnh, kiểm tra MIME/hash (tốn CPU).
   - `vyro-ai-worker`: Chạy AI Agent orchestrator, RAG embedding, tổng hợp analytics (chờ I/O LLM).
3. **Đường nâng cấp lên Microservices:** Khi `media` hoặc `messaging` hoặc `ai` quá tải, chỉ cần deploy riêng container của module đó và thay Internal Facade bằng HTTP/gRPC hoặc Redis Streams mà không phải viết lại logic nghiệp vụ.

---

## 2. Sơ đồ Kiến trúc Tổng thể

```mermaid
flowchart TB
    subgraph ClientLayer["Client Layer (Mobile-First PWA & Desktop)"]
        PWA["Next.js App Router + React + TS<br/>Tailwind + Framer Motion + Service Worker"]
        CamEd["WebRTC Camera + WebGL Filters<br/>Canvas Photo Editor + NLE Video Graph"]
    end

    subgraph EdgeLayer["Edge & CDN Layer"]
        CF["Cloudflare DNS / WAF / Rate Limit / SSL"]
        CDN["Cloudflare CDN (HLS Segments, Thumbnails, Images)"]
    end

    subgraph AppLayer["Application Layer (Dockerized Modular Monolith)"]
        API["FastAPI API Server (REST + WebSocket)"]
        subgraph Modules["Bounded Context Modules"]
            M1["users_auth"]
            M2["social_feed"]
            M3["media_pipeline"]
            M4["messaging"]
            M5["ai_studio & agents"]
            M6["creator_economy"]
            M7["commerce_hooks"]
            M8["admin_panel"]
        end
        API --> Modules
    end

    subgraph WorkerLayer["Async Workers (Same Codebase, Separate Containers)"]
        MW["Media Worker (ARQ + FFmpeg + libmagic)"]
        AW["AI / Analytics Worker (LLM Calls, Moderation, Rollups)"]
    end

    subgraph DataLayer["Data & Storage Layer"]
        PG[("PostgreSQL 16 + pgvector<br/>(Transactional Data + FTS + Embeddings)")]
        RD[("Redis 7<br/>(Cache, Rate Limit, Pub/Sub, Presence, Queue)")]
        R2Q[("S3/R2 Quarantine Bucket<br/>(Raw Chunk Uploads)")]
        R2P[("S3/R2 Public Media Bucket<br/>(HLS, MP4, WebP, Thumbnails)")]
    end

    subgraph External["External Providers"]
        GOOG["Google OAuth 2.0"]
        LLM["LLM Gateway Abstraction<br/>(Gemini / OpenAI / Anthropic / Local)"]
        PUSH["Web Push / FCM"]
    end

    PWA <-->|"HTTPS / WSS"| CF
    CF <--> API
    PWA <-->|"Direct Presigned Chunk PUT"| R2Q
    PWA <-->|"Stream HLS / Assets"| CDN
    CDN <--> R2P

    API <--> PG
    API <--> RD
    API <--> GOOG
    API -->|"Enqueue Jobs"| RD
    RD -->|"Consume Jobs"| MW
    RD -->|"Consume Jobs"| AW

    MW <-->|"Read Raw / Write Processed"| R2Q
    MW -->|"Upload Transcoded HLS/WebP"| R2P
    MW --> PG
    AW <--> LLM
    AW <--> PG
    AW --> PUSH
```

---

## 3. Lựa chọn Công nghệ (Tech Stack Justification)

| Thành phần | Công nghệ đề xuất | Lý do lựa chọn (Chi phí thấp & Mở rộng) |
| :--- | :--- | :--- |
| **Frontend & PWA** | Next.js (App Router), React 19, TypeScript, Tailwind CSS, Framer Motion, Serwist/Workbox | SSR cho Landing/Profile/Video SEO tốt; App Shell + IndexedDB giúp lưu bản nháp Camera/Editor offline và trải nghiệm mượt như native app. |
| **Video Player** | `hls.js` + Native `<video>` + IntersectionObserver | Tự động điều chỉnh bitrate theo băng thông (ABR), preload segment đầu của video tiếp theo trong Feed dọc. |
| **Client Media Studio** | WebRTC `getUserMedia`, WebGL2 Shaders, `OffscreenCanvas`, WebCodecs / `ffmpeg.wasm` | Xử lý filter camera, cắt ghép ảnh và cắt ghép video nhẹ ngay trên máy người dùng, giảm 60–80% tải CPU server. |
| **Backend API** | Python 3.12+, FastAPI, Pydantic v2, Uvicorn/Gunicorn | Tốc độ cao (async ASGI), schema validation chặt chẽ tự sinh OpenAPI, dùng chung hệ sinh thái Python cho cả AI Agent và Media Worker. |
| **Database chính** | PostgreSQL 16 (`pg_trgm`, `pgvector`) | Đảm bảo ACID, hỗ trợ Full-Text Search (FTS) + tìm kiếm mờ tiếng Việt và Vector Search (`pgvector`) ngay trong 1 DB — tiết kiệm chi phí thuê Elasticsearch hay Pinecone riêng ở giai đoạn đầu. |
| **Migration** | Alembic + SQLAlchemy 2.0 (Async) | Quản lý version schema chặt chẽ, rollback an toàn trong CI/CD. |
| **Cache, Queue & Pub/Sub** | Redis 7 + ARQ (Async Redis Queue) | Một dịch vụ Redis duy nhất đảm nhiệm: Cache Feed/Profile, Rate Limit, Online Presence, WebSocket Pub/Sub và Job Queue thay cho RabbitMQ/Celery nặng nề. |
| **Object Storage & CDN** | Cloudflare R2 (Production) / MinIO (Local Dev) + Cloudflare CDN | R2 tương thích hoàn toàn chuẩn S3 nhưng **miễn phí phí băng thông ra (Zero Egress Fee)** — yếu tố sống còn cho mạng xã hội video chi phí thấp. |
| **Media Processing** | FFmpeg 6/7 + `ffprobe` + `libmagic` + Pillow/libvips | Chuẩn công nghiệp xử lý HLS, nén H.264/AAC, tạo sprite/thumbnail và kiểm tra file nhị phân chống giả mạo. |
| **AI Abstraction** | Custom LLM Router (hoặc LiteLLM SDK) + Tool Registry | Tách biệt logic nghiệp vụ khỏi nhà cung cấp model; chuyển đổi dễ dàng giữa Gemini Flash (rẻ/nhanh cho Chatbot/Tagging) và model mạnh hơn (Creator/Planning Agent). |
| **DevOps & Monitoring** | Docker, Docker Compose, GitHub Actions, Caddy/Nginx, Prometheus + Grafana + Sentry (Free tier) | Triển khai lặp lại 100% giống nhau giữa Dev và Prod; Caddy tự động cấp chứng chỉ SSL Let's Encrypt. |

---

## 4. Kiến trúc Chi tiết các Luồng Trọng yếu

### 4.1. Luồng Upload Media, Chunk/Resume & FFmpeg Transcoding
Thiết kế tránh đi qua API Server đối với dữ liệu nhị phân lớn (Direct-to-Storage):

```mermaid
sequenceDiagram
    autonumber
    participant C as Client (PWA)
    participant A as FastAPI Media API
    participant R2Q as R2 Quarantine Bucket
    participant RD as Redis Queue (ARQ)
    participant W as Media Worker (FFmpeg)
    participant R2P as R2 Public CDN Bucket

    C->>A: POST /media/uploads/init (filename, size, mime, sha256, kind)
    A->>A: Check User Quota, Rate Limit, Validate Config Limits
    A->>R2Q: Create S3 Multipart Upload (upload_id)
    A-->>C: Return media_id, s3_upload_id, part_size (5MB), presigned_urls[]
    loop For each chunk (5MB) - Retry & Resume supported
        C->>R2Q: PUT chunk directly via Presigned URL
        R2Q-->>C: ETag
        C->>A: PATCH /media/uploads/{id}/parts (part_number, etag) [Optional checkpoint]
    end
    C->>A: POST /media/uploads/{id}/complete (parts[])
    A->>R2Q: CompleteMultipartUpload
    A->>RD: Enqueue media_process_job(media_id)
    A-->>C: 202 Accepted (status: QUEUED)

    W->>RD: Pop media_process_job
    W->>R2Q: Stream header / Download raw file to temp NVMe
    W->>W: Magic-bytes MIME check + ffprobe (duration <= 180s, <= 1080p)
    alt Invalid / Corrupt / Policy Violation
        W->>R2Q: Delete raw file
        W->>A: Update DB status = FAILED (reason) + WS Notify
    else Valid Video/Image
        W->>W: Strip EXIF (Image) OR FFmpeg Transcode (HLS 1080p/720p/480p + MP4 + Thumb)
        W->>R2P: Upload processed artifacts
        W->>R2Q: Delete raw quarantine file
        W->>A: Update DB status = READY + CDN URLs + Emit WS Event
    end
```

**Cơ chế chống Upload Spam & Tiết kiệm chi phí:**
- **Dedup bằng SHA-256:** Trước khi transcode, kiểm tra nếu `sha256` đã tồn tại và sạch (`READY`), cân nhắc tham chiếu metadata hoặc giới hạn tốc độ upload trùng lặp.
- **Quarantine Bucket TTL:** Mọi file chưa hoàn tất hoặc bị bỏ dở tự động hết hạn sau **24 giờ** nhờ Bucket Lifecycle Rule.
- **Giới hạn động:** Lưu trong bảng `system_configs` (`max_video_size_mb=250`, `max_video_duration_sec=180`, `max_video_height=1080`, `max_image_size_mb=20`, `max_images_per_post=10`), cache trên Redis.

### 4.2. Kiến trúc Trình chỉnh sửa Video (Hybrid NLE & Multi-layer Future-Ready)
Để vừa chạy nhanh trên điện thoại tầm trung, vừa mở rộng được nhiều lớp (multi-layer) và mẫu dựng sẵn (templates):
1. **Dữ liệu Project Graph JSON (`video_projects.timeline_json`):**
   - Lưu danh sách `tracks` (video, audio, text, sticker, effect), mỗi item có `z_index`, `start_ms`, `end_ms`, `source_media_id`, `trim_in_ms`, `trim_out_ms`, `speed`, `volume`, `transform` (`x, y, scale, rotation`), `keyframes[]`.
2. **Chiến lược Hybrid Export:**
   - **Client Export (Fast Path):** Nếu project chỉ cắt ghép đơn giản, 1 track video + 1 audio, thiết bị hỗ trợ WebCodecs -> xuất trực tiếp trên client rồi upload 1 file hoàn chỉnh.
   - **Server Render (Heavy/Template Path):** Nếu project có nhiều track chồng lớp, hiệu ứng chuyển cảnh phức tạp, phụ đề hoặc sử dụng Video Template -> Client upload các clip gốc (hoặc tham chiếu clip đã có) và gửi `Project Graph JSON` cho `vyro-media-worker` biên dịch thành lệnh `ffmpeg filter_complex` để render ổn định.

### 4.3. Kiến trúc Hệ thống Đề xuất Nội dung (Evolutionary Recommendation)
Thiết kế 3 giai đoạn để không bị "over-engineering" lúc mới chạy nhưng không phải đập đi xây lại:
- **Giai đoạn 1 (MVP — Heuristic & Velocity Scoring):**
  - Thu thập `watch_events` (thời lượng xem, hoàn thành, like, comment, share, bookmark, skip < 2s).
  - Điểm bài viết tính định kỳ mỗi 5–10 phút:
    `Score = (w1*CompletionRate + w2*Likes + w3*Comments + w4*Shares + w5*Bookmarks - w6*FastSkips) / (AgeHours + 2)^Gravity`
  - Kết hợp lọc nội dung đã xem (`Redis Bloom Filter` hoặc `Set` 7 ngày gần nhất) và tránh trùng lặp tác giả liên tiếp.
- **Giai đoạn 2 (Growth — Hybrid Interest Affinity + pgvector):**
  - Sinh vector sở thích người dùng và vector nội dung (từ caption/hashtag/âm thanh/ngành hàng) lưu vào `pgvector`.
  - Truy xuất ứng viên (Candidate Generation): 50% từ Vector Similarity (`user_interest_vec <-> post_vec`), 30% từ Trending/Velocity, 20% từ Khám phá ngẫu nhiên (Exploration) để tránh buồng vang (Filter Bubble).
- **Giai đoạn 3 (Scale — Feature Store & Two-Tower Ranking):**
  - Đẩy `watch_events` qua Kafka/ClickHouse; mô hình Two-Tower tách riêng phục vụ real-time scoring qua gRPC.

### 4.4. Kiến trúc AI Chatbot & Modular AI Agent System
```mermaid
flowchart LR
    User["User Request"] --> Guard["Input Guardrail & PII Scrubber"]
    Guard --> AuthCtx["Attach User Context & Permissions"]
    AuthCtx --> Orch["AI Orchestrator / Intent Router"]
    
    Orch --> Bot["AI Chatbot (RAG + Memory)"]
    Orch --> A1["Content Agent"]
    Orch --> A2["Video Agent"]
    Orch --> A3["Caption Agent"]
    Orch --> A4["Hashtag Agent"]
    Orch --> A5["Creator Agent"]
    Orch --> A6["Analytics Agent"]
    Orch --> A7["Support Agent"]
    Orch --> A8["Moderation Agent"]

    A1 & A2 & A3 & A4 & A5 & A6 & A7 & A8 --> LLM["LLM Provider Abstraction Layer<br/>(Model Routing + Fallback + Token Metering)"]
    Orch -->|"Read-only Tool"| DBRead["Safe Read Tools (Scoped by user_id)"]
    Orch -->|"Mutating Tool<br/>(publish/delete/send)"| HITL["Human-in-the-Loop Gate<br/>(Create PendingAction + Confirmation Token)"]
    HITL -->|"User Clicks Confirm"| Exec["Execute Domain Service"]
```

**Nguyên tắc an toàn bắt buộc của AI Agent:**
1. **Phân quyền theo Agent (Tool Allowlist):** `Analytics Agent` chỉ gọi tool đọc `creator_daily_stats` của đúng `user_id` hiện tại. `Moderation Agent` chỉ trả về điểm rủi ro & đề xuất gắn cờ, không tự xóa tài khoản.
2. **Xác nhận 2 bước (Human-in-the-Loop):** Bất kỳ hành động nào có tác động bên ngoài hoặc không thể hoàn tác (`publish_post`, `delete_post`, `send_message`, `update_privacy_settings`) sẽ dừng lại ở trạng thái `AWAITING_CONFIRMATION`, lưu payload dự kiến vào bảng `ai_pending_actions` (hết hạn sau 10 phút) và trả về thẻ xác nhận cho người dùng bấm **Chấp nhận / Từ chối**.
3. **LLM Provider Abstraction:** Định nghĩa interface chuẩn `LLMClient` (`chat()`, `stream()`, `embed()`, `structured_output()`). Hỗ trợ cấu hình model theo tác vụ (ví dụ: `caption` dùng model nhanh/rẻ; `creator_plan` dùng model suy luận cao; có fallback provider khi gặp rate limit 429).

### 4.5. Kiến trúc Nhắn tin Realtime & Thông báo
- **WebSocket Gateway:** Xác thực qua JWT ngắn hạn lúc handshake (hoặc ticket 1 lần cấp qua REST `/auth/ws-ticket` để không lộ JWT trên URL log).
- **Multi-worker Sync:** Khi người dùng A kết nối Worker 1 và người dùng B kết nối Worker 2, tin nhắn đi qua **Redis Pub/Sub channel** `user:{recipient_id}` để đẩy tới đúng kết nối WebSocket của B.
- **Trạng thái Online:** Client gửi heartbeat mỗi 25s -> cập nhật key `presence:user:{id}` trong Redis với TTL 60s.
- **Tin nhắn bền vững:** Luôn ghi PostgreSQL trước khi ACK cho người gửi và phát Pub/Sub để không bao giờ mất tin nhắn khi rớt socket.

---

## 5. Hạ tầng Triển khai, CI/CD & Quan sát (DevOps)

### 5.1. Giai đoạn Khởi đầu (Low-Cost Production Stack)
- **Compute:** 1 VPS hiệu năng cao (ví dụ: 8 vCPU, 16GB RAM, 160GB NVMe — ~\$25–\$40/tháng) chạy Docker Compose (`caddy`, `nextjs`, `vyro-api`, `vyro-media-worker`, `vyro-ai-worker`, `postgres`, `redis`) hoặc tách Managed DB khi cần.
- **Storage & CDN:** Cloudflare R2 (10GB miễn phí/tháng, \$0.015/GB sau đó, 0\$ egress) + Cloudflare Free CDN/WAF.
- **Email:** Resend / Amazon SES / Brevo (gói miễn phí hoặc ~\$1/10.000 email).

### 5.2. Pipeline CI/CD (GitHub Actions)
1. **PR Check:** Lint (`ruff`, `eslint`), Typecheck (`mypy`, `tsc`), Unit & Integration Test (`pytest`, `vitest`), Quét lỗ hổng dependency (`pip-audit`, `npm audit`), Build Docker image kiểm tra.
2. **Deploy Staging/Prod:** Build & push image lên GHCR -> SSH/Docker Context rollout có kiểm tra `/health/ready`, chạy `alembic upgrade head` tự động trước khi chuyển traffic.

### 5.3. Logging, Monitoring & Backup
- **Logging:** Structured JSON logs (`request_id`, `user_id`, `module`, `latency_ms`, `status_code`), không log mật khẩu, token hay nội dung PII nhạy cảm.
- **Monitoring:** Endpoint `/metrics` (Prometheus) đo request latency, tỷ lệ lỗi 5xx, độ dài Redis queue, thời gian transcode FFmpeg; Sentry bắt exception Frontend & Backend.
- **Backup & Disaster Recovery:**
  - `pg_dump` nén Zstd chạy tự động mỗi ngày lúc 03:00 UTC đẩy lên R2 Backup Bucket (mã hóa trước khi upload), lưu giữ 7 bản ngày + 4 bản tuần.
  - Mục tiêu RPO ≤ 24 giờ (MVP) -> ≤ 5 phút (Scale với WAL archiving); RTO ≤ 1 giờ.
