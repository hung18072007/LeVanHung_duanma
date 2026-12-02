# VYRO VIDEO EDITOR STUDIO — USER GUIDE

## 1. Khởi tạo & Quản lý Dự án
1. Đăng nhập VYRO và mở `/studio/video-editor` (hoặc nhấn **Dựng Video** từ `/create` hoặc Sidebar).
2. Nhấn vào tên dự án trên thanh trên cùng để đổi tên; dùng menu **Dự án** để **Tạo mới**, **Chuyển dự án**, **Nhân bản** hoặc **Xóa**.
3. Mọi chỉnh sửa trên timeline đều có **Autosave tự động sau ~2.2 giây** và lưu khôi phục tạm vào `sessionStorage` phòng trường hợp tải lại trang đột ngột.

## 2. Nhập Media & Dựng Timeline
- **Từ thiết bị**: Kéo thả hoặc bấm vào ô nhập ở tab **Media** (hỗ trợ Video MP4/WebM/MOV, Ảnh JPG/PNG/WebP). Tệp được tải qua Media Upload Pipeline (Prompt 06) và tự động thêm vào Timeline.
- **Từ Camera Studio**: Khi quay xong video trên `/camera` và xác nhận upload (`READY`), bấm **Mở Video Editor** — hoặc mở mục **Thư viện** trong tab Media để lấy lại clip đã lưu tạm từ Camera Studio.
- **Thao tác Timeline**:
  - Click clip để chọn; kéo thân clip để di chuyển (tự bám nam châm vào đầu/cuối clip khác và Playhead).
  - Kéo 2 mép trái/phải của clip để **Trim**.
  - Di chuyển Playhead (hoặc bấm `Space` / `<-` / `->`) và nhấn **Tách đôi (`S`)** để cắt clip thành 2 đoạn.
  - Chọn clip để chỉnh **Tốc độ** (`0.25x` → `4x`), **Âm lượng**, **Transform** (Scale/Rotate/Flip/Opacity/Fit/Fill), **9 thanh Chỉnh màu** + nút Reset, **Filter** và **Transition**.

## 3. Chữ, Phụ đề, Sticker & Audio
- Tab **Chữ**: Dùng 7 preset nhanh (`Modern`, `Minimal`, `Bold`, `Neon`, `Subtitle`, `Cinematic`, `Social Media`) hoặc nhập `.SRT` ở khung **Import SRT**.
- Tab **Sticker**: Thêm emoji sticker và chỉnh vị trí/xoay/animation ở panel bên phải.
- Tab **Audio**: Tải file MP3/WAV/M4A/AAC từ thiết bị, chỉnh âm lượng, `Fade In / Fade Out`, tắt tiếng hoặc tách đôi trên track Audio.

## 4. Xuất Video & Đăng bài
- Bấm **Xuất Video** ở góc phải -> chọn độ phân giải `720p`/`1080p`, FPS `30`/`60`, chất lượng, tên tệp `.mp4`.
- **Xuất MP4 trên Server (FFmpeg)**: Khởi chạy job bất đồng bộ qua worker. Khi đạt `100% Completed`, bạn có thể **Tải MP4** hoặc bấm **Đăng bài lên VYRO** để chuyển sang `/create` kèm `mediaId` sẵn sàng.
- **Xuất thử trên trình duyệt**: Tùy chọn dự phòng độc lập dùng Canvas 2D + `MediaRecorder` khi máy local chưa cài FFmpeg Server.
