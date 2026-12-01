# PRODUCT REQUIREMENTS DOCUMENT (PRD) — VYRO SOCIAL ECOSYSTEM

**Phiên bản:** 1.0.0  
**Trạng thái:** Approved for Architecture & Design  
**Định hướng:** Nền tảng mạng xã hội Video ngắn, Hình ảnh, Sáng tạo tích hợp AI & Thương mại xã hội (Commercial-grade, Mobile-first, Modular Monolith).

---

## 1. Tầm nhìn & Định vị Sản phẩm

### 1.1. Tuyên ngôn tầm nhìn (Product Vision)
**VYRO Social** là hệ sinh thái mạng xã hội thế hệ mới kết hợp giữa **khả năng lan truyền của video ngắn** (như TikTok), **trải nghiệm thẩm mỹ hình ảnh & kết nối cộng đồng** (như Instagram), **bộ công cụ sáng tạo trực tiếp trên trình duyệt/di động** (như CapCut), và **đồng hành sáng tạo bằng AI Agent** (AI Studio) — tạo tiền đề tự nhiên cho **Kinh tế sáng tạo (Creator Economy)** và **Thương mại xã hội (Social Commerce)**.

### 1.2. Bản sắc thương hiệu & Triết lý thiết kế (Brand Differentiation)
Tham khảo luồng trải nghiệm tích hợp sáng tạo–xem–mua sắm từ hệ sinh thái hiện đại (như mô hình clip + shop + AI), VYRO xây dựng bản sắc hoàn toàn độc lập:
- **Tên gọi & Tinh thần:** **VYRO** (Velocity + Viral + Visual + Aero) — nhanh, sắc nét, ưu tiên chuyển động mượt mà và không gian sáng tạo tập trung.
- **Ngôn ngữ thiết kế:** *Obsidian Studio* (nền tối sâu tương phản cao cho xem video và chỉnh sửa media không mỏi mắt, kèm chế độ *Crisp Daylight* cho đọc bài và quản trị).
- **Trải nghiệm cốt lõi:** "3 chạm từ ý tưởng đến xuất bản" — Người dùng mở app, quay/chọn media, nhờ AI gợi ý cắt dựng + caption, và xuất bản lên Feed với độ trễ tối thiểu.
- **Nguyên tắc vận hành giai đoạn đầu:** Tối ưu chi phí hạ tầng (Single VPS/Cloud node + Object Storage giá rẻ + CDN miễn phí/chi phí thấp), không dùng dữ liệu giả, mọi module đều phục vụ người dùng thật và có điểm mở rộng rõ ràng.

### 1.3. Nhóm người dùng mục tiêu (Target Personas)

| Persona | Mô tả | Nhu cầu chính | Giá trị VYRO mang lại |
| :--- | :--- | :--- | :--- |
| **Viewer / Explorer** | Người dùng phổ thông (16–35 tuổi) | Giải trí nhanh, khám phá xu hướng, tương tác, nhắn tin bạn bè | Feed mượt, tải video tức thì (HLS), tìm kiếm thông minh, chat realtime |
| **Casual Creator** | Người thích chia sẻ khoảnh khắc | Quay/chụp đẹp nhanh, chỉnh ảnh/video dễ không cần cài app ngoài | Camera tích hợp filter, Photo/Video Editor nhẹ ngay trong PWA, AI viết caption |
| **Pro Creator / KOL** | Nhà sáng tạo chuyên nghiệp | Lập kế hoạch đăng bài, phân tích số liệu sâu, kiếm tiền từ fan & brand | AI Studio (Content/Analytics/Creator Agent), Creator Dashboard, Tipping/Subscription |
| **Merchant / Brand (Tương lai)** | Nhãn hàng & người bán hàng | Gắn sản phẩm vào video ngắn, chuyển đổi đơn hàng trực tiếp | Social Commerce hooks (Product Tagging, Shop Tab, Affiliate Attribution) |
| **Moderator / Admin** | Đội ngũ vận hành nền tảng | Kiểm duyệt vi phạm nhanh, kiểm soát chi phí AI/lưu trữ, cấu hình hệ thống | Admin Dashboard tập trung, Moderation Agent hỗ trợ lọc tự động, Audit Log |

---

## 2. Yêu cầu Chức năng Chi tiết theo 11 Phân hệ

### 2.1. Phân hệ Người dùng & Định danh (`users_auth`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| USR-01 | Đăng ký Email/Password | Đăng ký bằng email, username duy nhất (`@handle`), mật khẩu mạnh (tối thiểu 8 ký tự, chữ hoa/thường/số). Gửi email xác thực OTP/link có hạn 15 phút. | P0 (MVP) |
| USR-02 | Đăng nhập & Session | Hỗ trợ đăng nhập bằng email hoặc username. Phát hành JWT Access Token (15 phút) + Refresh Token (30 ngày, xoay vòng/rotation). | P0 (MVP) |
| USR-03 | Đăng xuất | Thu hồi Refresh Token hiện tại (hoặc tất cả thiết bị) thông qua danh sách phiên hoạt động trong Redis/PostgreSQL. | P0 (MVP) |
| USR-04 | Quên & Đặt lại mật khẩu | Yêu cầu reset qua email (rate limit chống spam), token dùng 1 lần hết hạn sau 15 phút, thu hồi toàn bộ phiên cũ khi đổi mật khẩu thành công. | P0 (MVP) |
| USR-05 | Google OAuth 2.0 | Đăng nhập/đăng ký nhanh qua Google (PKCE + state validation). Tự động liên kết nếu email đã xác thực hoặc tạo tài khoản mới và yêu cầu chọn `@handle`. | P0 (MVP) |
| USR-06 | Hồ sơ cá nhân (Profile) | Hiển thị tên hiển thị, `@handle`, bio (tối đa 160 ký tự), liên kết ngoài, avatar, ảnh bìa, bộ đếm Follower/Following/Likes, tab Bài đăng / Video / Đã thích / Đã lưu (theo quyền riêng tư). | P0 (MVP) |
| USR-07 | Cập nhật Avatar & Ảnh bìa | Upload qua pipeline chuẩn, tự động crop/resize (Avatar: 256x256 & 64x64; Cover: 1500x500), chuyển định dạng WebP tối ưu băng thông. | P0 (MVP) |
| USR-08 | Theo dõi (Follow) | Theo dõi / Hủy theo dõi. Hỗ trợ tài khoản riêng tư (cần duyệt yêu cầu follow) ở cấu hình quyền riêng tư. | P0 (MVP) |
| USR-09 | Chặn (Block) | Người bị chặn không thể xem profile, bài viết, bình luận hoặc nhắn tin cho người chặn. Ẩn toàn bộ nội dung 2 chiều trên Feed và Search. | P0 (MVP) |
| USR-10 | Báo cáo người dùng | Báo cáo tài khoản mạo danh, quấy rối, spam, lừa đảo kèm bằng chứng/ghi chú để đưa vào hàng đợi kiểm duyệt. | P0 (MVP) |
| USR-11 | Cài đặt quyền riêng tư | Tài khoản công khai/riêng tư; ai có thể bình luận, ai có thể nhắn tin (Mọi người / Người theo dõi / Không ai); ẩn danh sách Đã thích; cho phép AI sử dụng ngữ cảnh hội thoại hay không. | P1 |
| USR-12 | Vô hiệu hóa & Xóa tài khoản | Vô hiệu hóa tạm thời (ẩn nội dung, có thể mở lại khi đăng nhập) hoặc Yêu cầu xóa vĩnh viễn (ân hạn 30 ngày, sau đó ẩn danh hóa dữ liệu cá nhân theo GDPR). | P1 |

### 2.2. Phân hệ Social Feed & Khám phá (`social_feed`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| FED-01 | Feed "Dành cho bạn" (For You) | Kết hợp video ngắn, bài ảnh và bài văn bản. MVP dùng thuật toán điểm kết hợp (Độ mới + Tỷ lệ tương tác + Hoàn thành xem + Khớp sở thích cơ bản); giai đoạn sau tích hợp Event Log + Two-Tower/Vector Ranking. | P0 (MVP) |
| FED-02 | Feed "Đang theo dõi" (Following) | Hiển thị bài viết mới nhất theo thời gian thực (reverse chronological + light freshness) từ những tài khoản người dùng đang theo dõi, loại trừ tài khoản bị chặn. | P0 (MVP) |
| FED-03 | Định dạng bài đăng đa dạng | Hỗ trợ 3 loại bài đăng chính: (1) Video ngắn toàn màn hình dọc (hỗ trợ cả video ngang), (2) Bài đăng hình ảnh (1–10 ảnh dạng carousel), (3) Bài viết văn bản (tối đa 2.200 ký tự, hỗ trợ hashtag & mention). | P0 (MVP) |
| FED-04 | Cuộn video liên tục (Vertical Player) | Trình phát video toàn màn hình vuốt dọc (snap scroll), preload thông minh video kế tiếp (`n+1`, `n+2`), tự động phát/tạm dừng theo viewport, điều chỉnh âm lượng/tua nhanh. | P0 (MVP) |
| FED-05 | Tương tác (Like, Bookmark, Share) | Like idempotent (tránh double-tap lệch số), Bookmark vào bộ sưu tập cá nhân, Share (copy link sâu có UTM/ref hoặc chia sẻ vào Messenger nội bộ). | P0 (MVP) |
| FED-06 | Bình luận & Trả lời (Comment/Reply) | Bình luận dưới bài viết, hỗ trợ trả lời lồng 2 cấp (Comment -> Reply), mention `@username`, like bình luận, ghim bình luận (dành cho tác giả), xóa/ẩn bình luận vi phạm. | P0 (MVP) |
| FED-07 | Hashtag & Xu hướng | Tự động phân tích `#hashtag` trong caption, liên kết đến trang tổng hợp hashtag, tính toán bảng xếp hạng xu hướng theo cửa sổ thời gian (24h/7d) bằng Redis Sorted Set. | P0 (MVP) |
| FED-08 | Tìm kiếm toàn cục (Search) | Tìm kiếm theo từ khóa cho Tài khoản, Video/Bài viết, Hashtag (và Âm thanh ở Phase 2). Giai đoạn đầu dùng PostgreSQL Full-Text Search (`tsvector` + `pg_trgm` không dấu/fuzzy), sẵn sàng tách OpenSearch/Meilisearch khi lớn. | P0 (MVP) |
| FED-09 | Lịch sử xem & Tín hiệu đề xuất | Ghi nhận thời lượng xem thực tế (`watch_duration_ms`), tỷ lệ hoàn thành (`completion_rate`), lượt xem lại (`rewatch`), skip nhanh (`<2s`) để vừa hiển thị Lịch sử xem cho người dùng, vừa làm dữ liệu huấn luyện cho Recommendation Engine tương lai. | P1 |

### 2.3. Phân hệ Camera (`studio_camera`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| CAM-01 | Điều khiển phần cứng | Truy cập WebRTC `getUserMedia`, chuyển đổi Camera trước/sau (`facingMode`), bật/tắt Flash (torch API trên Android/Chrome, screen-flash fallback cho camera trước/iOS), Zoom kỹ thuật số/quang học. | P1 |
| CAM-02 | Chụp ảnh & Quay video | Chế độ Chụp đơn và Quay video (giới hạn cấu hình tối đa 180 giây), hỗ trợ quay nhiều phân đoạn nối tiếp (multi-segment capture) trên thanh tiến trình. | P1 |
| CAM-03 | Hẹn giờ & Tỷ lệ khung hình | Hẹn giờ đếm ngược (Off / 3s / 10s), chọn tỷ lệ khung hình (`9:16`, `3:4`, `1:1`, `16:9`) kèm lưới căn chỉnh (Grid 3x3). | P1 |
| CAM-04 | Bộ lọc màu & Làm đẹp Realtime | Áp dụng shader WebGL/Canvas theo thời gian thực cho bộ lọc màu (LUTs) và hiệu ứng làm đẹp cơ bản (làm mịn da, tăng sáng khuôn mặt). | P1 |
| CAM-05 | Hiệu ứng AR | Tích hợp theo mô hình Progressive Enhancement: phát hiện năng lực WebGL2/WebAssembly để tải MediaPipe Face Mesh/Landmark cho sticker AR gắn mặt; thiết bị yếu tự động ẩn hoặc fallback sang filter 2D. | P2 |
| CAM-06 | Xem trước & Lưu bản nháp | Xem lại ngay sau khi quay/chụp; lưu bản nháp cục bộ vào IndexedDB (OPFS cho file lớn) kèm metadata cấu hình để chỉnh sửa tiếp hoặc khôi phục khi rớt mạng. | P1 |

### 2.4. Phân hệ Photo Editor (`studio_photo`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| PHO-01 | Biến đổi hình học | Cắt ảnh tự do hoặc theo tỷ lệ chuẩn (`1:1`, `4:5`, `9:16`, `16:9`), xoay 90°/tự do, lật ngang/dọc. | P1 |
| PHO-02 | Điều chỉnh thông số màu | Thanh trượt thời gian thực cho Độ sáng (Brightness), Độ tương phản (Contrast), Độ bão hòa (Saturation), Độ ấm, Vùng tối/sáng. | P1 |
| PHO-03 | Bộ lọc màu & Làm mờ (Blur) | Bộ preset màu đồng bộ với Camera; công cụ Blur (toàn ảnh, xuyên tâm/tilt-shift để làm nổi chủ thể). | P1 |
| PHO-04 | Sticker, Văn bản & Khung ảnh | Thêm sticker SVG/PNG kéo-thả/phóng-to/xoay; thêm lớp chữ tùy chọn font, màu sắc, viền/nền; chèn khung ảnh (Frames). | P1 |
| PHO-05 | Xuất ảnh chất lượng cao | Render không phá hủy (non-destructive edit state JSON -> xuất ảnh qua OffscreenCanvas độ phân giải lên tới 2048px/4K gốc, định dạng WebP/JPEG chất lượng 90–95%) để đưa thẳng vào luồng Upload. | P1 |

### 2.5. Phân hệ Video Editor (`studio_video`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| VID-01 | Timeline đa đoạn | Thêm nhiều clip video/ảnh lên timeline; cắt đầu/đuôi (trim), chia đôi clip (split), sắp xếp lại thứ tự (reorder), ghép nối liền mạch. | P1 |
| VID-02 | Xử lý âm thanh | Thêm nhạc nền từ thư viện hệ thống hoặc file cá nhân; điều chỉnh âm lượng độc lập giữa âm thanh gốc và nhạc nền; tách âm thanh (extract audio) thành track riêng. | P1 |
| VID-03 | Văn bản, Sticker & Chuyển cảnh | Chèn lớp văn bản/sticker có mốc thời gian xuất hiện (`start_ms`, `end_ms`) và tọa độ; thêm hiệu ứng chuyển cảnh (Fade, Slide, Zoom, Whip) giữa các clip. | P1 |
| VID-04 | Tốc độ & Slow Motion | Điều chỉnh tốc độ từng đoạn từ `0.25x` đến `4.0x` (có giữ cao độ âm thanh hoặc tắt tiếng khi slow-mo). | P1 |
| VID-05 | Phụ đề (Subtitles) | Nhập phụ đề thủ công theo mốc thời gian hoặc gọi AI Speech-to-Text (ASR) tự động tạo phụ đề tiếng Việt/Anh cho phép chỉnh sửa trước khi render. | P2 |
| VID-06 | Mẫu dựng sẵn (Video Templates) | Hệ thống mẫu JSON định nghĩa sẵn số lượng slot video/ảnh, beat nhạc, hiệu ứng chuyển cảnh và text placeholder — người dùng chỉ cần thay clip vào các slot. | P2 |
| VID-07 | Kiến trúc NLE đa lớp tương lai | Toàn bộ project Video Editor lưu dưới dạng **Project Graph JSON** (chứa `tracks[]`, `clips[]`, `z_index`, `keyframes[]`). Thiết kế Hybrid Rendering: chỉnh sửa nhẹ xuất bằng WebCodecs/FFmpeg.wasm trên client; project nặng/template gửi Project JSON + raw media lên Server FFmpeg Worker render để đảm bảo tốc độ và không sập trình duyệt di động. | P1 (Schema) / P2 (Multi-layer) |

### 2.6. Phân hệ Upload Media & Xử lý Video (`media_pipeline`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| MED-01 | Giới hạn cấu hình động | Mặc định (lưu trong DB/Config để Admin điều chỉnh không cần deploy lại): Video ≤ **250MB**, thời lượng ≤ **180 giây (3 phút)**, độ phân giải tối đa **1080p**; Ảnh ≤ **20MB**, tối đa **10 ảnh/bài**. Định dạng: `MP4, MOV, WebM` và `JPG, PNG, WEBP`. | P0 (MVP) |
| MED-02 | Chunk Upload & Resume | Chia file lớn thành các chunk (mặc định 5MB/chunk) upload trực tiếp lên S3-compatible Storage qua Presigned Multipart URLs; lưu trạng thái các part đã xong để tiếp tục (resume) nếu mất mạng mà không phải upload lại từ đầu. | P0 (MVP) |
| MED-03 | Kiểm tra bảo mật & Định dạng | Kiểm tra kép: Client kiểm tra sơ bộ; Backend kiểm tra MIME type thực tế bằng **Magic Bytes** (libmagic) + kiểm tra metadata bằng `ffprobe` (codec, duration, resolution, tránh bomb video/giả mạo đuôi file). | P0 (MVP) |
| MED-04 | Hàng đợi & Transcoding FFmpeg | Sau khi upload xong, đẩy job vào Redis Queue. Worker tải từ bucket tạm (`quarantine/raw`), thực hiện: xóa EXIF/GPS nhạy cảm trên ảnh, nén video H.264/AAC tối ưu dung lượng, tạo các biến thể HLS Adaptive Bitrate (`1080p`, `720p`, `480p`) + 1 MP4 fallback, trích xuất Thumbnail (JPG/WebP + sprite preview). | P0 (MVP) |
| MED-05 | CDN & Trạng thái xử lý | Lưu kết quả vào bucket công khai đứng sau CDN (Cloudflare R2 + CDN). Client theo dõi tiến độ qua WebSocket event hoặc polling endpoint (`QUEUED` -> `PROCESSING` -> `READY` / `FAILED`). | P0 (MVP) |
| MED-06 | Dọn dẹp & Chống Spam Upload | Tự động xóa file ở bucket tạm nếu upload bỏ dở quá 24h (Lifecycle rule + Cron cleanup) hoặc file lỗi validation. Chống spam: rate limit theo user/IP, giới hạn quota GB/ngày theo cấp độ tài khoản, kiểm tra SHA-256 hash để tái sử dụng hoặc chặn spam file lặp lại. | P0 (MVP) |

### 2.7. Phân hệ AI Chatbot (`ai_assistant`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| BOT-01 | Trợ lý hỏi đáp & Hướng dẫn app | Trả lời thắc mắc và hướng dẫn sử dụng các tính năng của VYRO (dựa trên kho tài liệu sản phẩm được index qua pgvector RAG). | P1 |
| BOT-02 | Hỗ trợ sáng tạo nhanh | Viết caption theo phong cách (hài hước, chuyên nghiệp, GenZ, bán hàng), đề xuất bộ hashtag theo chủ đề, gợi ý kịch bản/ý tưởng video theo xu hướng. | P1 |
| BOT-03 | Phân tích nội dung | Nhận đầu vào là bản nháp bài viết, kịch bản hoặc số liệu hiệu suất của chính người dùng để góp ý điểm cải thiện (hook 3 giây đầu, CTA, bố cục). | P1 |
| BOT-04 | Quản lý ngữ cảnh & Quyền riêng tư | Lưu lịch sử hội thoại theo phiên (`ai_threads`). Người dùng có quyền xóa lịch sử chat, tắt tính năng ghi nhớ dài hạn (Long-term Memory), và hệ thống tự động lọc thông tin nhạy cảm (PII) trước khi gửi qua LLM provider bên thứ 3. | P1 |

### 2.8. Phân hệ Hệ thống AI Agent (`ai_agents`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| AGT-01 | Kiến trúc Orchestrator & Modular Agents | Một Router/Orchestrator điều phối 8 Agent chuyên biệt qua LLM Provider Abstraction Layer: **Content Agent**, **Video Agent**, **Caption Agent**, **Hashtag Agent**, **Creator Agent**, **Analytics Agent**, **Support Agent**, **Moderation Agent**. | P2 |
| AGT-02 | Phân quyền & Xác thực ngữ cảnh | Mỗi Agent chỉ được cấp bộ công cụ (Tools) tối thiểu theo nguyên tắc Least Privilege (ví dụ: Analytics Agent chỉ đọc thống kê của `current_user_id`; Moderation Agent chỉ đọc báo cáo & gắn cờ, không tự ý xóa vĩnh viễn tài khoản). | P2 |
| AGT-03 | Cơ chế Xác nhận (Human-in-the-Loop) | **Bắt buộc:** Mọi hành động thay đổi trạng thái quan trọng (`publish_post`, `delete_post`, `send_message`, `update_privacy`, `schedule_post`) không bao giờ được Agent tự thực thi ngầm. Agent tạo một `PendingAction` có tóm tắt rõ ràng và mã xác nhận; hệ thống chỉ thực thi khi User bấm nút **Xác nhận** trên UI. | P2 |
| AGT-04 | Kiểm soát chi phí & Quota | Giới hạn token/ngày theo gói người dùng (Free / Creator Pro), cache kết quả prompt phổ biến trên Redis, hỗ trợ chuyển đổi linh hoạt giữa model nhẹ (Flash/Mini) cho tác vụ đơn giản và model mạnh cho lập kế hoạch. | P2 |

### 2.9. Phân hệ Nhắn tin Realtime (`messaging`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| MSG-01 | Chat cá nhân & Chat nhóm | Nhắn tin 1-1 và tạo nhóm chat (tối đa 100 thành viên mặc định), đổi tên/ảnh nhóm, thêm/xóa thành viên, rời nhóm. Tuân thủ quyền riêng tư tin nhắn (chặn người lạ nếu user cài đặt). | P1 |
| MSG-02 | Gửi Media & File | Gửi ảnh, video ngắn, chia sẻ bài viết VYRO (Rich Post Card), và file đính kèm (PDF/DOC/ZIP trong giới hạn 25MB) thông qua pipeline upload bảo mật. | P1 |
| MSG-03 | Trạng thái Realtime | Hiển thị đang nhập (`typing...`), trạng thái Online/Hoạt động gần đây (Redis TTL heartbeat), và trạng thái Đã nhận / Đã xem (`read_receipts`). | P1 |
| MSG-04 | Thông báo & An toàn | Đẩy thông báo realtime qua WebSocket (khi đang mở app) và Web Push / FCM (khi đóng app). Hỗ trợ chặn người gửi, tắt thông báo hội thoại, và báo cáo tin nhắn vi phạm. | P1 |

### 2.10. Phân hệ Kinh tế Sáng tạo & Thương mại tương lai (`creator_economy`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| CRE-01 | Creator Dashboard | Biểu đồ tăng trưởng lượt xem, tỷ lệ xem hết video, nguồn traffic (For You / Following / Search), nhân khẩu học người theo dõi, bài viết hiệu quả nhất (7d/30d/90d). | P2 |
| CRE-02 | Chương trình kiếm tiền & Ví Creator | Theo dõi điều kiện tham gia (ví dụ: số follower, lượt xem hợp lệ), sổ cái giao dịch bất biến (`wallet_ledger`), lịch sử thu nhập và yêu cầu rút tiền (Payout). | P3 |
| CRE-03 | Quà tặng ảo & Hội viên | Tặng quà ảo (Virtual Gifts) trên video/profile; đăng ký thành viên trả phí hàng tháng (Creator Subscription) để xem nội dung độc quyền. | P3 |
| CRE-04 | Quảng cáo & Social Commerce Hooks | Đánh dấu nội dung tài trợ (`is_sponsored`), tích hợp sẵn bảng dữ liệu liên kết sản phẩm (`commerce_products`, `post_product_tags`) để mở rộng thành sàn thương mại xã hội (giỏ hàng, affiliate, livestream bán hàng) mà không phải đập bỏ schema bài đăng. | P3 (Schema sẵn từ P1) |

### 2.11. Phân hệ Quản trị Hệ thống (`admin_panel`)
| Mã | Chức năng | Mô tả yêu cầu nghiệp vụ | Độ ưu tiên |
| :--- | :--- | :--- | :--- |
| ADM-01 | Quản lý Nội dung & Tài khoản | Tìm kiếm, tạm khóa (suspend), cấm vĩnh viễn (ban), xác minh tích xanh (verified), gỡ hoặc ẩn bài đăng/video/bình luận vi phạm. | P0 (MVP) |
| ADM-02 | Hàng đợi Báo cáo & Kiểm duyệt | Xử lý các báo cáo từ người dùng và các nội dung bị Moderation Agent tự động gắn cờ (NSFW, bạo lực, bản quyền, spam) theo mức độ ưu tiên. | P0 (MVP) |
| ADM-03 | Quản lý AI & Hạ tầng | Theo dõi mức tiêu thụ token LLM theo ngày, bật/tắt từng AI Agent (Kill-switch), chỉnh sửa system prompt mẫu; xem dung lượng Object Storage đang chiếm dụng, dọn file mồ côi. | P1 |
| ADM-04 | Cấu hình Động & Nhật ký (Audit Log) | Thay đổi giới hạn upload, feature flags, tỷ lệ phí Creator mà không cần khởi động lại server. Mọi thao tác của Admin/Moderator đều ghi bất biến vào `audit_logs` (ai, làm gì, đối tượng nào, lý do, IP, thời gian). | P0 (MVP) |

---

## 3. Yêu cầu Phi chức năng (Non-Functional Requirements)

1. **Hiệu năng (Performance):**
   - Thời gian phản hồi API đọc Feed/Profile: **P95 < 200ms** (nhờ Redis cache + query tối ưu).
   - Thời gian bắt đầu phát video đầu tiên (Time-to-First-Frame): **< 800ms** trên mạng 4G thông qua CDN + HLS segment nhỏ (2 giây/segment).
   - Tốc độ chuyển trang trên PWA: **< 100ms** với App Shell caching và Optimistic UI cho Like/Follow/Bookmark.
2. **Khả năng mở rộng & Chi phí (Scalability & Cost Efficiency):**
   - Kiến trúc **Modular Monolith** cho phép chạy toàn bộ hệ thống MVP trên 1–2 máy chủ (App + Worker) và 1 Managed PostgreSQL/Redis hoặc Docker Compose tự host, tối ưu chi phí giai đoạn đầu nhưng tách được Media Worker / AI Worker / Messaging Service ra node riêng bất kỳ lúc nào.
3. **Độ tin cậy (Reliability):**
   - Tác vụ xử lý video (FFmpeg) phải có cơ chế Retry với Exponential Backoff và Dead-Letter Queue (DLQ).
   - Upload chunk chịu lỗi mạng cục bộ, tự nối lại phiên upload trong vòng 24 giờ.
4. **Bảo mật & Quyền riêng tư (Security & Privacy):**
   - Tuân thủ OWASP API Security Top 10, mã hóa TLS 1.3 trên đường truyền, bcrypt/Argon2id cho mật khẩu, xóa EXIF/GPS mặc định trên ảnh người dùng tải lên, không để lộ link gốc chưa qua kiểm duyệt.
5. **Khả năng truy cập & Đa nền tảng (PWA & Mobile-first):**
   - Thiết kế chuẩn Mobile-first (màn hình 360px–430px làm gốc), hỗ trợ cài đặt PWA (Add to Home Screen), phím tắt đầy đủ trên Desktop (J/K hoặc mũi tên lên xuống chuyển video, Space tạm dừng, M tắt tiếng).
