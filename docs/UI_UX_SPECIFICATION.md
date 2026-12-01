# UI/UX SPECIFICATION — VYRO SOCIAL ECOSYSTEM

**Hệ thống Thiết kế:** *VYRO Obsidian Studio* (Dark-first mặc định cho trải nghiệm Video/Studio, hỗ trợ chuyển sang *Crisp Daylight* Light Mode trong Cài đặt).  
**Nguyên tắc thiết kế:** Mobile-first (375px làm chuẩn), điều hướng bằng ngón cái (Thumb-zone navigation), chuyển cảnh mượt (Framer Motion 60fps), không sao chép bất kỳ giao diện nền tảng nào khác.

---

## 1. Ngôn ngữ Thiết kế & Hệ thống Nhận diện (Design System)

### 1.1. Bảng màu (Color Tokens)
- **Dark Mode (Mặc định):**
  - `bg-canvas`: `#09090D` (Đen Obsidian sâu, không đen tuyệt đối `#000` để giữ chiều sâu lớp)
  - `bg-surface`: `#12131A` (Thẻ nội dung, thanh điều hướng)
  - `bg-elevated`: `#1B1D27` (Modal, Bottom Sheet, AI Drawer)
  - `text-primary`: `#F4F5F8` | `text-secondary`: `#9CA3AF` | `border-subtle`: `rgba(255,255,255,0.08)`
- **Màu thương hiệu (Brand Accents):**
  - `accent-primary`: `#6D5DFB` (Tím Electric Indigo — đại diện cho Sáng tạo & AI)
  - `accent-secondary`: `#00E5C3` (Xanh Ngọc Pulse — đại diện cho Tương tác trực tiếp & Năng lượng)
  - `accent-commerce`: `#FF5C7C` (Hồng Coral — nút Quay/Like/Sản phẩm nổi bật)
- **Ngữ nghĩa:** `success: #22C55E`, `warning: #F59E0B`, `danger: #EF4444`.

### 1.2. Typography & Spacing
- **Font chữ:** `Plus Jakarta Sans` (Tiêu đề/Brand), `Inter` (Nội dung/UI), `JetBrains Mono` (Số liệu Analytics, Timeline ms).
- **Khung vỏ thích ứng (Adaptive App Shell):**
  - **Mobile (< 768px):** Nội dung toàn màn hình + **Bottom Tab Bar** 5 nút (`Trang chủ`, `Khám phá`, `Nút + Tạo`, `Tin nhắn`, `Hồ sơ`).
  - **Tablet (768px–1024px):** **Left Rail** thu gọn 72px (chỉ icon) + Vùng nội dung trung tâm.
  - **Desktop (> 1024px):** Layout 3 vùng — **Left Sidebar** (240px: điều hướng + AI Studio + Tài khoản) | **Center Stage** (Feed video tỉ lệ 9:16 hoặc Bảng quản trị) | **Right Panel** (320px: Xu hướng, Gợi ý kết nối, hoặc Khung Bình luận/AI Assistant).

---

## 2. Đặc tả Chi tiết 20 Màn hình

### Màn hình 1: Landing Page (`/`)
- **Layout:** Hero Split toàn màn hình với video preview động mờ nền + Thanh Header tối giản + 3 khối tính năng (Feed tốc độ cao, Studio Camera/Editor, AI Co-Creator) + Footer.
- **Thành phần:** Logo VYRO, Preview tương tác (dạng thẻ chồng nghiêng mô phỏng Feed + Timeline + AI Card), CTA chính, Social Proof thực tế (chỉ hiện số liệu thực khi có).
- **Nút chức năng:** `Khám phá ngay` (vào Guest Feed), `Đăng nhập`, `Tạo tài khoản`, `Cài đặt PWA`.
- **Hành vi:** Khi cuộn xuống, các thẻ tính năng trượt vào mượt mà bằng Framer Motion (`whileInView`); nếu user đã đăng nhập từ trước, tự động chuyển hướng vào `/feed`.
- **Responsive:** Mobile xếp dọc 1 cột, CTA ghim đáy tiện bấm; Desktop 2 cột (55% text/CTA – 45% interactive showcase).
- **Loading / Empty / Error:** Loading dùng Skeleton cho video hero; Empty (nếu chưa có video nổi bật từ API) hiển thị minh họa vector tĩnh; Error mạng vẫn hiển thị trang giới thiệu tĩnh nhờ SSG/ISR.

### Màn hình 2: Login (`/login`)
- **Layout:** Thẻ Auth trung tâm (max-width 420px) trên nền Obsidian có hiệu ứng ánh sáng gradient nhẹ ở góc.
- **Thành phần:** Logo VYRO, nút Google OAuth nổi bật trên đầu, đường phân cách, ô nhập Email/Username, ô Mật khẩu (có nút hiện/ẩn), link Quên mật khẩu, nút Đăng nhập.
- **Nút chức năng:** `Tiếp tục với Google`, `Đăng nhập`, `Quên mật khẩu?`, `Chưa có tài khoản? Đăng ký`.
- **Hành vi:** Validate inline khi blur; nhấn Enter submit form; tự động chuyển về trang trước đó (`?redirect=...`) sau khi đăng nhập thành công.
- **Responsive:** Mobile full-height padding 20px; Desktop căn giữa màn hình.
- **Loading / Empty / Error:** Loading nút quay spinner + vô hiệu hóa input chống double-submit; Error hiển thị banner đỏ rõ ràng ("Sai tên đăng nhập hoặc mật khẩu" / "Tài khoản bị tạm khóa đến...").

### Màn hình 3: Register (`/register`)
- **Layout:** Tương tự Login, chia 2 bước mượt mà: Bước 1 (Thông tin đăng ký) -> Bước 2 (Nhập mã OTP 6 số xác thực Email).
- **Thành phần:** Nút Google OAuth, ô Email, ô `@username` (kiểm tra trùng lặp realtime debounce 400ms), Tên hiển thị, Mật khẩu + thanh đo độ mạnh mật khẩu, checkbox điều khoản.
- **Nút chức năng:** `Đăng ký`, `Gửi lại mã OTP (đếm ngược 60s)`, `Quay lại sửa email`.
- **Hành vi:** Tự động gợi ý `@username` sạch từ email/tên; ô OTP tự nhảy con trỏ khi gõ hoặc dán 6 chữ số.
- **Responsive:** Mobile ưu tiên bàn phím số (`inputMode="numeric"`) ở bước OTP.
- **Loading / Empty / Error:** Loading hiện spinner kiểm tra `@username` và khi submit; Error báo cụ thể từng trường (email đã tồn tại, mật khẩu chưa đủ chữ hoa/số, OTP sai/hết hạn).

### Màn hình 4: Home Feed (`/feed` — Tab "Dành cho bạn")
- **Layout:** Mobile: Video toàn màn hình 100dvh, thanh chuyển Tab (`Đang theo dõi | Dành cho bạn`) + icon Tìm kiếm nổi trong suốt ở trên. Desktop: Cột giữa trình phát dọc bo góc 16px, thanh tương tác dọc bên phải video, nút mũi tên Lên/Xuống chuyển video.
- **Thành phần:** Video Player (HLS), Carousel ảnh (nếu bài ảnh) hoặc Card văn bản, thông tin tác giả góc dưới trái (Avatar, `@handle`, nút `+ Follow`, Caption 2 dòng + `Xem thêm`, Hashtag link, Audio badge), cụm nút tương tác bên phải (Like, Comment, Bookmark, Share).
- **Nút chức năng:** `Play/Pause` (chạm màn hình), `Tắt/Bật tiếng`, `Like`, `Mở ngăn Bình luận`, `Lưu`, `Chia sẻ`, `Nhấn giữ` (mở menu: Không quan tâm / Báo cáo / Tốc độ 2x).
- **Hành vi:** CSS `scroll-snap-type: y mandatory`; video vào viewport ≥ 60% tự phát, ra khỏi viewport tự dừng; gửi `watch_events` khi lướt qua; preload video `n+1`.
- **Responsive:** Mobile tràn viền trừ Bottom Bar; Desktop hiển thị kèm thanh tiến trình tua ở đáy video.
- **Loading / Empty / Error:** Loading hiện Shimmer đen toàn khung + khung xương avatar/text; Empty (khi hết nội dung mới) nút `Làm mới bảng tin`; Error mất mạng hiện nút `Thử lại` + phát video đã cache nếu có.

### Màn hình 5: Following Feed (`/feed?tab=following`)
- **Layout:** Dùng chung Shell với Home Feed nhưng ưu tiên hiển thị thanh Story/Creator mới đăng ở phía trên (hoặc danh sách bài hỗn hợp Video + Ảnh + Văn bản dạng Feed dọc).
- **Thành phần:** Thanh ngang Avatar các tài khoản đang theo dõi có chấm sáng (có bài mới trong 24h), luồng bài viết theo thời gian thực.
- **Nút chức năng:** Chuyển tab `Dành cho bạn`, `Bỏ qua / Hủy theo dõi`, tương tác Like/Comment/Share/Bookmark.
- **Hành vi:** Nhấn vào avatar trên thanh ngang lọc nhanh bài của người đó; kéo xuống trên đỉnh để Pull-to-Refresh.
- **Responsive:** Thanh avatar cuộn ngang mượt trên Mobile; Desktop hiển thị dạng lưới hoặc cột giữa rộng 600px cho bài Ảnh/Văn bản.
- **Loading / Empty / Error:** Loading skeleton 3 thẻ bài viết; **Empty State đặc thù** (khi chưa follow ai): hiển thị minh họa + danh sách "Nhà sáng tạo nổi bật gợi ý theo dõi nhanh"; Error hiện thông báo lỗi tải kèm nút thử lại.

### Màn hình 6: Explore (`/explore`)
- **Layout:** Thanh Tìm kiếm ghim đầu trang + Thanh chip Danh mục cuộn ngang (`Tất cả`, `Âm nhạc`, `Công nghệ`, `Ẩm thực`, `Làm đẹp`, `Template Hot`) + Lưới Masonry/Grid 2–4 cột.
- **Thành phần:** Banner sự kiện/xu hướng, thẻ Hashtag đang lên (`#trending`), thẻ Video/Ảnh tỷ lệ 3:4 hiển thị thumbnail, icon lượt xem và avatar tác giả.
- **Nút chức năng:** Chọn danh mục lọc, bấm vào Hashtag, bấm vào Thẻ bài đăng (mở Video Detail).
- **Hành vi:** Hover trên Desktop phát preview video tắt tiếng 3 giây; cuộn vô tận (Infinite Scroll) dùng cursor pagination.
- **Responsive:** Mobile 2 cột; Tablet 3 cột; Desktop 4–5 cột.
- **Loading / Empty / Error:** Loading lưới 12 ô Shimmer; Empty hiện "Chưa có xu hướng ở mục này"; Error hiện nút tải lại từng phần.

### Màn hình 7: Search (`/search`)
- **Layout:** Thanh input tìm kiếm lớn (autofocus) + Lịch sử tìm kiếm & Gợi ý từ khóa (khi chưa gõ) -> Chuyển sang Tabs kết quả (`Tất cả`, `Tài khoản`, `Video & Bài viết`, `Hashtag`) khi đã gõ.
- **Thành phần:** Ô tìm kiếm có nút xóa `X`, danh sách từ khóa gần đây, thẻ User (có nút Follow nhanh), lưới Video/Bài viết, danh sách `#hashtag` kèm số bài.
- **Nút chức năng:** `Xóa từng lịch sử`, `Xóa tất cả`, `Follow`, `Chuyển tab lọc`.
- **Hành vi:** Debounce 300ms gợi ý autocomplete khi gõ; nhấn Enter lưu từ khóa vào lịch sử cục bộ và tải trang kết quả.
- **Responsive:** Mobile toàn màn hình; Desktop căn giữa max-width 840px.
- **Loading / Empty / Error:** Loading hiện skeleton theo tab; Empty ("Không tìm thấy kết quả cho '...' — Thử từ khóa ngắn hơn hoặc kiểm tra chính tả"); Error hiện cảnh báo kết nối.

### Màn hình 8: Video Detail (`/post/[id]`)
- **Layout:** Desktop: Chia đôi 2 cột (Trái: Trình phát Video/Carousel ảnh nền tối 60%; Phải: Thông tin tác giả, Caption, Hashtag, Khu vực Bình luận & Reply 40%). Mobile: Video ghim 40–50% phía trên (hoặc toàn màn hình) và bảng thông tin + bình luận cuộn bên dưới.
- **Thành phần:** Thanh tua video có thumbnail preview khi rê chuột, nút chọn chất lượng (`Auto / 1080p / 720p / 480p`), tốc độ (`0.5x – 2x`), phụ đề CC, cây bình luận 2 cấp (Gốc -> Xem thêm X câu trả lời), khung nhập bình luận ghim đáy.
- **Nút chức năng:** `Like`, `Bookmark`, `Chia sẻ`, `Follow`, `Ghim bình luận` (nếu là tác giả), `Trả lời`, `Thích bình luận`, `Báo cáo`, `Hỏi AI phân tích video` (nếu là chủ bài viết).
- **Hành vi:** Nếu bài viết là Carousel ảnh, hỗ trợ vuốt/bấm mũi tên chuyển ảnh kèm chấm chỉ báo `1/10`; nhấn `Trả lời` tự điền `@username` vào ô nhập.
- **Responsive:** Tự chuyển từ Split-view (Desktop) sang Stacked-view (Mobile).
- **Loading / Empty / Error:** Loading video spinner + skeleton 4 dòng comment; Empty comment ("Hãy là người đầu tiên bình luận!"); Error 404/Bài đã xóa hoặc tài khoản riêng tư hiển thị màn hình thông báo quyền truy cập rõ ràng.

### Màn hình 9: Create Post (`/create`)
- **Layout:** Quy trình 2 bước hoặc Split-panel gọn gàng: Vùng Chọn/Xem trước Media (hoặc chọn bài Văn bản) + Form thông tin bài đăng.
- **Thành phần:** Khu vực kéo-thả/chọn file (hiển thị giới hạn: Video ≤ 250MB / 3 phút / 1080p; Ảnh ≤ 20MB / tối đa 10 ảnh), thanh tiến trình Chunk Upload + nút Tạm dừng/Tiếp tục, nút chuyển nhanh sang `Quay Camera` / `Chỉnh sửa Ảnh` / `Chỉnh sửa Video`, ô Caption (đếm 2200 ký tự, tự highlight `#hashtag` & `@mention`), nút `AI Viết Caption & Hashtag`, cài đặt Quyền riêng tư (`Công khai`, `Người theo dõi`, `Chỉ mình tôi`), công tắc `Cho phép bình luận`.
- **Nút chức năng:** `Chọn từ thiết bị`, `Mở Camera`, `Mở Studio Editor`, `Gợi ý AI`, `Lưu nháp`, `Đăng bài`.
- **Hành vi:** Bắt đầu Chunk Upload ngay khi user chọn file xong (upload nền trong lúc user đang gõ caption); kiểm tra trạng thái `READY` từ WebSocket trước khi bật nút `Đăng bài` (hoặc cho phép bấm "Đăng ngay khi xử lý xong").
- **Responsive:** Mobile xếp dọc 1 cột, nút `Đăng bài` ghim đáy; Desktop 2 cột (Preview trái – Form phải).
- **Loading / Empty / Error:** Loading hiển thị `% upload` từng chunk và trạng thái `Đang nén & xử lý video (FFmpeg)...`; Empty hiển thị dropzone mời chọn file hoặc viết bài chữ; Error (file quá 250MB, sai định dạng, quá 180s, rớt mạng) hiện thẻ lỗi kèm nút `Tiếp tục tải lên (Resume)` nếu rớt mạng.

### Màn hình 10: Camera (`/studio/camera`)
- **Layout:** Tràn màn hình 100dvh không có Bottom Tab Bar, điều khiển nổi trên luồng video trực tiếp.
- **Thành phần:** Khung ngắm live WebRTC, thanh trên cùng (`Đóng X`, `Flash`, `Hẹn giờ 3s/10s`, `Tỷ lệ 9:16 | 3:4 | 1:1`, `Lưới 3x3`, `Đổi Camera`), thanh trượt Zoom dọc bên phải + nút `Bộ lọc màu` + nút `Làm đẹp` + nút `Hiệu ứng AR` (chỉ hiện nếu thiết bị hỗ trợ), cụm đáy (`Thư viện bản nháp`, Nút Chụp/Quay đa đoạn trung tâm với vòng tiến trình, nút chuyển chế độ `Ảnh | Video`, nút `Tiếp tục` khi đã quay ≥ 1 đoạn).
- **Nút chức năng:** `Chụp/Quay`, `Xóa đoạn vừa quay`, `Xem trước`, `Lưu bản nháp`, `Chuyển sang Editor`.
- **Hành vi:** Giữ hoặc chạm để quay; quay nhiều đoạn nối tiếp trên thanh progress bar có vạch chia; bấm `Xem trước` phát lặp lại clip vừa quay trước khi sang Editor/Create Post.
- **Responsive:** Tối ưu cho Mobile dọc; trên Desktop hiện khung tỷ lệ căn giữa + thông báo chọn Webcam.
- **Loading / Empty / Error:** Loading xin quyền Camera/Mic; Empty (chưa cấp quyền) hiện hướng dẫn bật quyền trình duyệt + nút `Chọn file từ máy thay thế`; Error (thiết bị không có camera) tự gợi ý chuyển sang Upload từ thiết bị.

### Màn hình 11: Photo Editor (`/studio/photo`)
- **Layout:** Trên: Thanh công cụ (`Quay lại`, `Hoàn tác/Làm lại`, `Lưu nháp`, `Xuất ảnh & Tiếp tục`). Giữa: Canvas xem trước ảnh chiếm 65% chiều cao. Dưới: Thanh Tab công cụ (`Cắt/Xoay`, `Điều chỉnh`, `Bộ lọc`, `Blur`, `Văn bản`, `Sticker`, `Khung ảnh`) + thanh trượt thông số chi tiết.
- **Thành phần:** Canvas tương tác hỗ trợ pinch-to-zoom, thanh trượt Brightness/Contrast/Saturation, dải thumbnail Bộ lọc màu realtime, bảng chọn Sticker/Font/Khung.
- **Nút chức năng:** `So sánh Gốc/Đã sửa` (nhấn giữ), `Reset tất cả`, `Xuất ảnh chất lượng cao`.
- **Hành vi:** Mọi chỉnh sửa lưu dạng JSON không phá hủy; kéo Sticker/Văn bản có đường gióng căn giữa nam châm (snap guide).
- **Responsive:** Mobile thanh công cụ nằm dưới; Desktop thanh công cụ nằm dạng panel bên phải.
- **Loading / Empty / Error:** Loading khi nạp ảnh gốc độ phân giải cao hoặc đang export OffscreenCanvas; Empty (vào trực tiếp URL chưa có ảnh) mời chọn ảnh; Error (ảnh hỏng/hết bộ nhớ trình duyệt) cho phép tải bản nhẹ hơn hoặc quay lại Create Post.

### Màn hình 12: Video Editor (`/studio/video`)
- **Layout:** Studio tối giản lấy cảm hứng bàn dựng chuyên nghiệp:
  - **Top Bar:** Đóng, Tên dự án, Lưu nháp, Chọn độ phân giải xuất, Nút `Xuất Video`.
  - **Preview Monitor (45%):** Màn hình phát video + nút Play/Pause, mốc thời gian `00:12.4 / 00:45.0`.
  - **Multi-track Timeline (35%):** Thước đo thời gian, Track Video chính (có thumbnail filmstrip + nút `+` thêm clip), Track Âm thanh/Nhạc (hiển thị sóng âm), Track Chữ/Sticker/Phụ đề (sẵn sàng nhiều lớp).
  - **Bottom Action Bar (20%):** Ngữ cảnh động — không chọn clip hiện (`Thêm Clip`, `Âm thanh`, `Văn bản`, `Sticker`, `Bộ lọc`, `Phụ đề`, `Mẫu dựng sẵn`); chọn clip hiện (`Tách`, `Tốc độ/Slow-mo`, `Âm lượng`, `Tách âm thanh`, `Chuyển cảnh`, `Xóa`).
- **Hành vi:** Kéo 2 đầu clip để cắt (trim); kéo thả đổi vị trí clip; chạm biểu tượng chuyển cảnh giữa 2 clip để chọn Fade/Slide/Zoom; có nút `Gọi Video Agent` để AI gợi ý điểm cắt/nhịp dựng.
- **Responsive:** Mobile tối ưu thao tác chạm ngón tay (hit-area ≥ 44px); Desktop mở rộng timeline toàn chiều ngang và panel thuộc tính bên trái.
- **Loading / Empty / Error:** Loading hiện thanh tiến trình render Client WebCodecs hoặc Server FFmpeg (`Đang kết xuất... 45%`); Empty mời chọn clip hoặc chọn từ `Video Templates`; Error khi trình duyệt không đủ RAM xuất client -> tự động gợi ý nút `Kết xuất trên Server`.

### Màn hình 13: AI Chat (`/ai/chat`)
- **Layout:** Mobile: Giao diện hội thoại toàn màn hình + nút mở Drawer lịch sử phiên bên trái. Desktop: 2 cột (Trái 260px: Danh sách cuộc trò chuyện + nút `Chat mới`; Phải: Khung chat AI).
- **Thành phần:** Thẻ gợi ý tác vụ nhanh khi bắt đầu (`Viết caption viral`, `Tìm bộ hashtag`, `Gợi ý 5 ý tưởng video`, `Hướng dẫn dùng VYRO`), bong bóng tin nhắn hỗ trợ Markdown + nút `Copy nhanh` / `Áp dụng vào bài nháp`, ô nhập liệu đa dòng + công tắc `Ghi nhớ ngữ cảnh` (đồng bộ Privacy).
- **Nút chức năng:** `Chat mới`, `Dừng tạo (Stop generating)`, `Sao chép`, `Xóa lịch sử chat`.
- **Hành vi:** Phản hồi Stream từng chữ (SSE) tạo cảm giác tức thì; nếu người dùng đính kèm link/ID bài viết, hiển thị chip ngữ cảnh ngay trên ô nhập.
- **Responsive:** Drawer lịch sử trượt vào trên Mobile, ghim cố định trên Desktop.
- **Loading / Empty / Error:** Loading hiện chỉ báo AI đang suy nghĩ + stream token; Empty hiện 4 thẻ gợi ý thông minh; Error (hết quota AI hoặc lỗi kết nối) hiện thông báo rõ hạn mức còn lại và nút `Thử lại`.

### Màn hình 14: AI Studio (`/ai/studio`)
- **Layout:** Bảng điều khiển sáng tạo gồm: Thẻ chọn **8 AI Agent chuyên biệt** (Content, Video, Caption, Hashtag, Creator, Analytics, Support, Moderation-Admin) + Khu vực **Không gian làm việc Agent** + Ngăn **Hành động chờ xác nhận (Pending Actions)**.
- **Thành phần:** Lưới thẻ Agent (mô tả vai trò & quyền hạn của từng Agent), Form đầu vào có cấu trúc (ví dụ Creator Agent hỏi: Chủ đề kênh, Số ngày lập lịch, Mục tiêu), Bảng kết quả tương tác (lịch đăng bài dạng lịch, bảng phân tích, danh sách kịch bản), **Thẻ Xác nhận HITL** (hiển thị chính xác nội dung sẽ đăng/xóa/gửi kèm 2 nút `Xác nhận thực thi` & `Hủy bỏ`).
- **Nút chức năng:** `Chạy Agent`, `Chỉnh sửa trước khi xác nhận`, `Xác nhận thực thi`, `Từ chối`.
- **Hành vi:** Agent chỉ chạy đọc dữ liệu và đề xuất; mọi hành động ghi đều sinh thẻ xác nhận có đồng hồ đếm ngược 10 phút.
- **Responsive:** Mobile xếp dạng tab (`Chọn Agent | Kết quả | Chờ duyệt`); Desktop hiển thị đa khung song song.
- **Loading / Empty / Error:** Loading hiển thị từng bước Agent đang làm ("Đang đọc thống kê 30 ngày -> Đang lập lịch..."); Empty giới thiệu tác dụng của Agent; Error (quyền không đủ hoặc hết token) hiển thị giải thích minh bạch.

### Màn hình 15: Messenger (`/messages`)
- **Layout:** Desktop: 2 cột (Trái: Danh sách hội thoại + Thanh tìm kiếm + Trạng thái Online chấm xanh; Phải: Khung chat chi tiết). Mobile: Màn hình danh sách -> chạm vào mở màn hình chi tiết hội thoại.
- **Thành phần:** Danh sách hội thoại có preview tin nhắn cuối + badge số tin chưa đọc; khung chat có bong bóng tin nhắn, xem trước ảnh/video/file đính kèm, Rich Card khi chia sẻ bài viết VYRO, dòng `Đang nhập...`, dấu `Đã xem` kèm avatar nhỏ dưới tin nhắn cuối.
- **Nút chức năng:** `Tạo nhóm chat`, `Gửi ảnh/video/file`, `Ghi âm/Emoji`, `Trả lời (Swipe/Reply)`, `Chặn / Báo cáo / Tắt thông báo`.
- **Hành vi:** Realtime qua WebSocket; tin nhắn gửi hiển thị ngay ở trạng thái "Đang gửi" -> chuyển "Đã gửi" -> "Đã xem"; tự cuộn xuống đáy khi có tin mới (trừ khi user đang đọc tin cũ phía trên, lúc đó hiện nút `Tin nhắn mới ↓`).
- **Responsive:** Master-Detail tự thu gọn thành 2 trang trên Mobile.
- **Loading / Empty / Error:** Loading skeleton 6 dòng hội thoại; Empty ("Chưa có tin nhắn nào — Bắt đầu trò chuyện với bạn bè"); Error mất kết nối WebSocket hiện thanh vàng nhỏ trên đầu `Đang kết nối lại...` và tự sync lại tin nhắn bị lỡ khi có mạng.

### Màn hình 16: Notification (`/notifications`)
- **Layout:** Danh sách tập trung căn giữa (Desktop max-width 680px) với các bộ lọc chip (`Tất cả`, `Thích`, `Bình luận`, `Theo dõi`, `Hệ thống & Studio`).
- **Thành phần:** Nhóm theo thời gian (`Mới nhất`, `Hôm nay`, `Tuần này`), mỗi dòng gồm Avatar người tác động, icon loại thông báo, nội dung ngắn, thumbnail bài viết liên quan (hoặc nút `Theo dõi lại`), chấm xanh chưa đọc.
- **Nút chức năng:** `Đánh dấu tất cả đã đọc`, `Theo dõi lại`, `Xem chi tiết`.
- **Hành vi:** Chạm vào thông báo tự đánh dấu đã đọc và điều hướng thẳng tới bài viết/bình luận/hồ sơ tương ứng.
- **Responsive:** 1 cột thống nhất trên mọi kích thước.
- **Loading / Empty / Error:** Loading 8 dòng skeleton; Empty ("Mọi thứ đều yên tĩnh — Chưa có thông báo mới"); Error hiện nút `Tải lại`.

### Màn hình 17: User Profile (`/@username`)
- **Layout:** Ảnh bìa phía trên -> Avatar chồng viền nổi -> Tên, `@handle`, tích xanh, Bio, Link, Bộ đếm (`Đang theo dõi`, `Người theo dõi`, `Lượt thích`) -> Cụm nút hành động -> Thanh Tabs (`Video & Bài đăng`, `Đã lưu` [chỉ chủ nhân], `Đã thích` [theo quyền riêng tư]).
- **Thành phần:** Lưới 3 cột thumbnail 3:4 (video hiện icon lượt xem ở góc dưới), menu `...` (Chặn, Báo cáo, Sao chép link hồ sơ).
- **Nút chức năng:** Nếu là mình: `Chỉnh sửa hồ sơ`, `Creator Dashboard`, `Cài đặt`; nếu là người khác: `Theo dõi / Đang theo dõi`, `Nhắn tin`, `...`.
- **Hành vi:** Bấm vào bài viết trong lưới mở Video Detail giữ ngữ cảnh danh sách của Profile để lướt tiếp; chuyển tab tải dữ liệu lazy.
- **Responsive:** Mobile lưới 3 cột sát nhau; Desktop max-width 960px lưới 4 cột thoáng hơn.
- **Loading / Empty / Error:** Loading skeleton header + lưới 9 ô; Empty ("Chưa có bài viết nào" — nếu là mình có nút `Tạo bài đầu tiên`); Error (Tài khoản riêng tư / Đã bị chặn / Không tồn tại) hiển thị màn hình khóa hoặc 404 rõ ràng.

### Màn hình 18: Creator Dashboard (`/creator`)
- **Layout:** Bố cục Bảng điều khiển (KPI Cards hàng trên -> Biểu đồ đường & Cột giữa -> Bảng Top Bài viết & Trạng thái Kiếm tiền bên dưới).
- **Thành phần:** Bộ lọc thời gian (`7 ngày`, `30 ngày`, `90 ngày`), 4 thẻ KPI (Lượt xem, Giờ xem, Tỷ lệ tương tác, Follower mới kèm `% tăng/giảm`), biểu đồ tăng trưởng (SVG/Recharts nhẹ), bảng xếp hạng Top 10 bài viết, khối `Creator Economy` (Điều kiện bật kiếm tiền, Ví thu nhập, Quà tặng/Hội viên, Mục Sản phẩm sắp ra mắt).
- **Nút chức năng:** `Đổi khoảng thời gian`, `Hỏi Analytics Agent phân tích sâu`, `Xem ví & Rút tiền` (khi đủ điều kiện).
- **Hành vi:** Chạm vào điểm trên biểu đồ xem tooltip chi tiết ngày; bấm vào bài viết trong bảng để xem phân tích riêng bài đó.
- **Responsive:** Mobile thẻ KPI xếp lưới 2x2, biểu đồ vuốt ngang; Desktop 4 thẻ ngang + 2 cột biểu đồ.
- **Loading / Empty / Error:** Loading skeleton từng card và biểu đồ; Empty (Creator mới chưa có dữ liệu) hiển thị hướng dẫn 3 bước tăng lượt xem đầu tiên; Error hiện nút làm mới số liệu.

### Màn hình 19: Settings (`/settings`)
- **Layout:** Desktop: Menu danh mục bên trái (240px) + Form chi tiết bên phải. Mobile: Danh sách menu phân nhóm -> chạm vào mở trang con.
- **Thành phần:** 6 nhóm cài đặt: (1) Tài khoản & Bảo mật (Đổi mật khẩu, Google liên kết, Phiên đăng nhập đang hoạt động), (2) Quyền riêng tư (Tài khoản riêng tư, Ai được bình luận/nhắn tin, Ẩn đã thích, Lịch sử xem), (3) AI & Dữ liệu (Bật/tắt bộ nhớ AI, Xóa lịch sử AI, Cá nhân hóa Feed), (4) Thông báo (Push/Email), (5) Giao diện (Dark/Light, Ngôn ngữ), (6) Quản lý tài khoản (Vô hiệu hóa tạm thời / Yêu cầu xóa vĩnh viễn).
- **Nút chức năng:** `Lưu thay đổi`, `Đăng xuất thiết bị khác`, `Xóa lịch sử xem`, `Vô hiệu hóa / Xóa tài khoản` (mở modal nhập mật khẩu xác nhận).
- **Hành vi:** Toggle chuyển công tắc cập nhật Optimistic kèm toast thông báo "Đã lưu"; thao tác nguy hiểm luôn có bước xác nhận 2 lần.
- **Responsive:** Master-detail chuyển sang Drill-down navigation trên Mobile.
- **Loading / Empty / Error:** Loading skeleton cho danh sách phiên đăng nhập; Empty (nếu chưa có tài khoản bị chặn trong mục Danh sách chặn) hiện "Bạn chưa chặn ai"; Error hiện thông báo ngay cạnh trường bị lỗi.

### Màn hình 20: Admin Dashboard (`/admin`)
- **Layout:** Giao diện quản trị chuyên dụng (Desktop-first nhưng vẫn xem nhanh được trên Tablet/Mobile): Sidebar trái cố định (`Tổng quan`, `Báo cáo & Kiểm duyệt`, `Người dùng`, `Bài đăng & Video`, `AI Control`, `Lưu trữ Media`, `Cấu hình Hệ thống`, `Nhật ký Audit`) + Header tìm kiếm nhanh + Vùng bảng dữ liệu/biểu đồ.
- **Thành phần:** Thẻ sức khỏe hệ thống (API Latency, Redis Queue Depth, FFmpeg Jobs, R2 Storage GB, Chi phí LLM hôm nay), Hàng đợi Báo cáo có bộ lọc mức độ ưu tiên & điểm AI Moderation kèm trình xem nhanh nội dung bị báo cáo, Bảng người dùng (tìm, suspend, ban, cấp tích xanh), Công tắc Kill-switch từng AI Agent, Trình chỉnh sửa JSON `system_configs`, Bảng Audit Log chỉ đọc.
- **Nút chức năng:** `Duyệt / Gỡ bài`, `Tạm khóa / Cấm tài khoản` (bắt buộc nhập lý do), `Bật/Tắt Agent`, `Dọn file rác Storage`, `Lưu cấu hình`.
- **Hành vi:** Mọi thao tác Ban/Gỡ bài/Đổi cấu hình mở Modal xác nhận bắt buộc nhập `Lý do` để ghi `audit_logs`.
- **Responsive:** Mobile/Tablet tự ẩn Sidebar thành Drawer và chuyển bảng thành danh sách thẻ (Card Table).
- **Loading / Empty / Error:** Loading skeleton cho bảng và biểu đồ; Empty hàng đợi báo cáo ("Tuyệt vời! Không còn báo cáo nào chờ xử lý"); Error (`403 Forbidden` nếu không đủ quyền Role) chuyển về màn hình từ chối truy cập.
