# SECURITY REQUIREMENTS — VYRO SOCIAL ECOSYSTEM

**Tiêu chuẩn tham chiếu:** OWASP ASVS Level 2, OWASP API Security Top 10, OWASP Top 10 for LLM Applications.  
**Nguyên tắc cốt lõi:** Phòng thủ theo chiều sâu (Defense-in-Depth), Đặc quyền tối thiểu (Least Privilege), Không tin cậy dữ liệu đầu vào từ Client (Zero Trust on Client Input).

---

## 1. Bảo mật Xác thực & Quản lý Phiên (AuthN & Session)

1. **Băm mật khẩu (Password Hashing):** Sử dụng **Argon2id** (`memory_cost >= 65536 KiB`, `time_cost >= 3`, `parallelism >= 1`) qua thư viện `argon2-cffi`. Tuyệt đối không dùng MD5, SHA-1, SHA-256 trần hoặc bcrypt không kiểm soát độ dài >72 byte.
2. **Chiến lược Token (JWT + Refresh Rotation):**
   - **Access Token:** JWT ký bằng **Ed25519 (EdDSA)** hoặc **RS256**, thời hạn ngắn **15 phút**, chứa `sub`, `role`, `jti`, `iat`, `exp`. Không lưu dữ liệu nhạy cảm (email, SĐT) trong payload JWT.
   - **Refresh Token:** Chuỗi ngẫu nhiên mật mã học 256-bit, chỉ lưu **SHA-256 hash** trong bảng `auth_sessions`, gửi qua `HttpOnly; Secure; SameSite=Lax` Cookie trên Web PWA.
   - **Token Reuse Detection:** Mỗi lần `/auth/refresh` cấp Refresh Token mới trong cùng `token_family_id` và vô hiệu hóa token cũ. Nếu token cũ bị gửi lại lần 2 (dấu hiệu bị đánh cắp) -> hệ thống lập tức thu hồi toàn bộ `token_family_id` đó và buộc đăng nhập lại.
3. **Google OAuth 2.0:** Bắt buộc dùng **PKCE (`code_challenge` S256)** và tham số `state` lưu trong Redis (TTL 5 phút) để chống CSRF và Authorization Code Interception. Chỉ chấp nhận email có `email_verified == true` từ Google ID Token.
4. **WebSocket Authentication:** Không truyền Access Token qua URL query string (tránh lộ trong access logs/proxy). Client gọi `POST /auth/ws-ticket` để nhận ticket ngẫu nhiên 1 lần (TTL 30 giây trong Redis) rồi kết nối `/ws/v1?ticket=...`.
5. **Chống Brute-force & Enumeration:**
   - Giới hạn tốc độ đăng nhập: tối đa 10 lần/IP/15 phút và khóa tạm tài khoản 15 phút sau 5 lần sai liên tiếp (Exponential Lockout).
   - `/auth/forgot-password` và `/auth/register` trả thông điệp trung tính hoặc thời gian xử lý đồng nhất để chống dò tìm email tồn tại.

---

## 2. Phân quyền & Kiểm soát Truy cập (AuthZ & Privacy)

1. **Phân quyền RBAC & Ownership Check (Chống BOLA/IDOR):**
   - Mọi endpoint truy xuất/sửa/xóa tài nguyên (`posts`, `media_assets`, `editor_projects`, `ai_threads`, `conversations`) bắt buộc kiểm tra quyền sở hữu hoặc thành viên hợp lệ tại tầng Service (`resource.owner_id == current_user.id`) trước khi trả dữ liệu.
   - Không dùng ID tự tăng (`1, 2, 3...`); toàn bộ dùng `UUID` để ngăn quét vét tài nguyên.
2. **Thực thi Chặn (Block) & Tài khoản Riêng tư (Private):**
   - Mọi truy vấn Feed, Search, Comments, Profile, Messaging phải đi qua bộ lọc `BlockFilter` thống nhất: nếu A chặn B (hoặc B chặn A), cả hai phía đều nhận `404` hoặc `403` và ẩn hoàn toàn khỏi kết quả tìm kiếm/đề xuất.
   - Tài khoản riêng tư (`is_private_account=true`): chỉ hiển thị bài đăng cho người có `user_follows.status == 'ACCEPTED'`.
3. **Bảo mật Khu vực Quản trị (`/admin/*`):**
   - Tách biệt Role rõ ràng: `MODERATOR` (duyệt báo cáo, gỡ bài, tạm khóa), `ADMIN` (ban tài khoản, quản lý AI/Storage, xem Audit Log), `SUPER_ADMIN` (thay đổi `system_configs`).
   - Bắt buộc ghi nhận `audit_logs` bất biến cho mọi thao tác thay đổi trạng thái (kèm lý do và IP). Khuyến nghị bật IP Allowlist hoặc 2FA bắt buộc cho tài khoản `ADMIN` / `SUPER_ADMIN` trước khi ra production.

---

## 3. Bảo mật Upload Media & Đường ống FFmpeg

Upload video/ảnh là bề mặt tấn công lớn nhất của mạng xã hội. VYRO áp dụng mô hình **Cách ly 2 vùng (Quarantine-to-Public)**:

1. **Cách ly Bucket:**
   - File người dùng tải lên chỉ được đi vào **Quarantine Bucket** (không có quyền truy cập public từ Internet).
   - Chỉ `vyro-media-worker` sau khi kiểm tra sạch mới xuất kết quả sang **Public CDN Bucket**.
2. **Presigned URL Giới hạn chặt:**
   - Presigned PUT URL có thời hạn ngắn (≤ 60 phút), ràng buộc `Content-Length` và `part_number`, chỉ cấp phát sau khi kiểm tra Quota và Rate Limit.
3. **Kiểm tra Định dạng Thực tế (Anti-Spoofing):**
   - Không tin phần mở rộng file (`.mp4`, `.jpg`) hay `Content-Type` header từ trình duyệt.
   - Worker đọc 4KB đầu tiên để kiểm tra **Magic Bytes (`libmagic`)** khớp whitelist (`MP4, MOV, WebM, JPEG, PNG, WebP`), sau đó chạy `ffprobe` kiểm tra cấu trúc container hợp lệ.
4. **Bảo vệ FFmpeg & Image Decoder:**
   - Chống **Decompression Bomb / Pixel Flood** (ảnh 50KB nhưng giải nén ra 50000x50000 px gây tràn RAM): giới hạn cứng kích thước pixel tối đa (`MAX_IMAGE_PIXELS = 40_000_000`) trước khi decode.
   - Chống **Lỗ hổng FFmpeg (SSRF / Arbitrary File Read qua playlist m3u8 giả mạo)**:
     - Cấm FFmpeg đọc file mạng (`-protocol_whitelist file,pipe` hoặc chặn `http,https,concat` từ input không tin cậy).
     - Chạy `vyro-media-worker` trong container **không quyền root**, không có quyền truy cập nội mạng DB chính, giới hạn cứng CPU/RAM (`mem_limit`), và đặt timeout tối đa cho mỗi job (`180s`).
5. **Xóa Siêu dữ liệu Nhạy cảm (EXIF/GPS Stripping):**
   - Toàn bộ ảnh người dùng upload (Avatar, Cover, Bài đăng, Ảnh chat) đều được re-encode/strip toàn bộ EXIF, XMP, IPTC (tọa độ GPS chụp ảnh, tên thiết bị) trước khi đưa lên CDN.
6. **Chống Upload Spam & Phishing File:**
   - Giới hạn dung lượng upload/ngày theo uy tín tài khoản (tài khoản mới chưa xác thực lâu: tối đa 1GB/ngày; tài khoản xác thực: 5GB/ngày).
   - Tệp đính kèm trong Messenger (`DOCUMENT`) khi tải về từ CDN phải ép header `Content-Disposition: attachment` và phục vụ từ **tên miền CDN tách biệt** (ví dụ `cdn.vyro-media.com` thay vì `vyro.social`) để ngăn XSS (Stored SVG/HTML XSS) ăn cắp cookie phiên.

---

## 4. Bảo mật Hệ thống AI Chatbot & AI Agent (OWASP LLM)

1. **Chống Prompt Injection & System Prompt Leakage:**
   - Tách biệt rõ ràng System Instructions và User Input bằng cấu trúc message role chuẩn của LLM API; bổ sung lớp kiểm tra Input Guardrail phát hiện các mẫu vượt rào phổ biến.
   - Tuyệt đối không đặt API Key, chuỗi kết nối DB hay logic bí mật vào System Prompt.
2. **Bảo vệ Quyền riêng tư Dữ liệu (PII Scrubber):**
   - Trước khi gửi ngữ cảnh sang nhà cung cấp LLM bên thứ 3, bộ lọc tự động ẩn/thay thế email, số điện thoại, số CCCD/thẻ ngân hàng nếu xuất hiện trong đoạn hội thoại.
   - Tôn trọng cờ `user_privacy_settings.allow_ai_memory`: nếu tắt, không lưu vector ngữ cảnh dài hạn và gửi cờ `no-store/opt-out` cho LLM API nếu nhà cung cấp hỗ trợ.
3. **Nguyên tắc Đặc quyền Tối thiểu cho AI Agent:**
   - Tool của Agent luôn nhận `current_user_id` từ **Token đã xác thực của Server**, **tuyệt đối không để LLM tự truyền `user_id` làm tham số** (ngăn AI Agent bị lừa đọc dữ liệu người dùng khác).
4. **Cổng Xác nhận Con người (Human-in-the-Loop Gate):**
   - Mọi công cụ thay đổi dữ liệu quan trọng (`PUBLISH_POST`, `DELETE_POST`, `SEND_MESSAGE`, `UPDATE_PRIVACY`, `SCHEDULE_POST`) **không có quyền thực thi trực tiếp**.
   - Chúng chỉ tạo bản ghi `ai_pending_actions` (hết hạn sau 10 phút). Chỉ khi người dùng thật bấm nút xác nhận qua REST endpoint có CSRF/Auth hợp lệ, hệ thống mới thực thi.
5. **Chống Lạm dụng Chi phí AI (Denial of Wallet):**
   - Token Bucket Rate Limit trên Redis theo User (ví dụ: Free 30 lượt/ngày, Creator Pro 300 lượt/ngày) + giới hạn cứng `max_tokens` đầu ra + cơ chế ngắt khẩn cấp (Kill-switch) trong Admin Panel.

---

## 5. Bảo mật API, WebSocket & Frontend (OWASP API & Web)

| Mối đe dọa | Biện pháp phòng vệ bắt buộc trên VYRO |
| :--- | :--- |
| **SQL Injection** | 100% truy vấn qua SQLAlchemy ORM parameterized queries; cấm nối chuỗi SQL trực tiếp kể cả trong tìm kiếm FTS. |
| **XSS (Cross-Site Scripting)** | React tự escape JSX; cấm `dangerouslySetInnerHTML` (nếu render Markdown ở AI Chat phải qua `rehype-sanitize` whitelist). Thiết lập **Content-Security-Policy (CSP)** chặt chẽ. |
| **CSRF** | API dùng `Authorization: Bearer` header (miễn nhiễm CSRF); cookie Refresh dùng `SameSite=Lax` + kiểm tra `Origin/Referer` header ở `/auth/refresh`. |
| **Mass Assignment** | Toàn bộ input đi qua **Pydantic v2 Schema** tách biệt (`UserCreate`, `UserUpdate`) — không bao giờ truyền thẳng dict request vào ORM model (tránh tự sửa `role='ADMIN'` hoặc `is_verified=true`). |
| **Rate Limiting & DDoS** | Lớp 1: Cloudflare WAF/Bot Fight Mode. Lớp 2: Redis Sliding Window Rate Limiter theo IP & `user_id` (tách riêng nhóm Auth, Upload, AI, Social Read/Write). |
| **WebSocket Flood** | Giới hạn tối đa 3 kết nối đồng thời/user (hoặc 5 thiết bị), giới hạn kích thước frame ≤ 64KB, và tốc độ gửi ≤ 10 sự kiện/giây trên mỗi kết nối. |
| **Security Headers** | Bật `Strict-Transport-Security` (HSTS), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`. |

---

## 6. Quyền riêng tư, Lưu trữ Bí mật & Hạ tầng (DevSecOps)

1. **Vòng đời Xóa Tài khoản (GDPR / Bảo vệ Dữ liệu cá nhân):**
   - Khi user yêu cầu xóa tài khoản (`POST /users/me/delete-request`): tài khoản chuyển sang `DEACTIVATED` ngay lập tức, ẩn toàn bộ nội dung trên Feed.
   - Sau **30 ngày ân hạn** (tránh xóa nhầm hoặc bị chiếm tài khoản tạm thời), Cron Job tự động: xóa email/oauth/password, thay `username` thành `deleted_<hash>`, xóa media ở R2, và ẩn danh hóa các bản ghi thống kê bắt buộc giữ lại (`wallet_ledger_entries` giữ theo quy định kế toán nhưng tách khỏi PII).
2. **Quản lý Secrets:**
   - Không commit `.env`, API Key, Private Key vào Git (bật secret scanning trên GitHub). Production nạp secrets qua Docker Secrets / Cloud Secret Manager; xoay vòng JWT signing key định kỳ (hỗ trợ `kid` đa khóa).
3. **Hardening Container & Mạng:**
   - PostgreSQL và Redis không mở port ra Internet công cộng (`0.0.0.0`), chỉ lắng nghe trên Docker internal network.
   - Container chạy dưới non-root user (`UID 10001`), Read-only root filesystem (ngoại trừ thư mục `/tmp` cho FFmpeg worker).
   - Quét lỗ hổng image bằng `Trivy` và dependency bằng `pip-audit` / `npm audit` trong mỗi PR CI/CD.
