# VYRO SOCIAL — VIDEO PROCESSING & HLS PIPELINE

## 1. Yêu cầu FFmpeg / FFprobe (`video_service.py`)
- Có thể cấu hình đường dẫn qua `.env`: `FFMPEG_PATH`, `FFPROBE_PATH`, `FFMPEG_THREADS=2`, `FFMPEG_TIMEOUT_SECONDS=150`.
- Trên Docker production (`infra/docker/api.Dockerfile`), `ffmpeg` được cài sẵn qua `apt-get`. Trên Windows local dev, cài FFmpeg và đưa vào `PATH` (hoặc cấu hình `FFMPEG_PATH` / `FFPROBE_PATH`).

## 2. Quy trình kiểm tra & Transcode an toàn
1. **Probe Metadata:** Thực thi `ffprobe` bằng danh sách tham số cố định (không nối chuỗi shell, bật `-protocol_whitelist file`, timeout 30s) để lấy `duration`, `width`, `height`, `codec_name`.
2. **Kiểm tra giới hạn:** Từ chối nếu không có video stream, duration <= 0, duration vượt `media.video.max_duration_sec` (180s), hoặc độ phân giải vượt ngưỡng cho phép.
3. **Sinh biến thể khi có FFmpeg:**
   - **Poster / Thumbnail:** Ảnh JPEG từ khung hình đầu (`thumb.jpg`, scale max width 720px).
   - **MP4 Fallback:** H.264 (`libx264`, `-preset veryfast`, `-crf 24`) + AAC 128k + `-movflags +faststart`.
   - **360p Variant:** Tạo tự động khi video nguồn `>= 720p`.
   - **HLS VOD:** Phân mảnh thành các segment 2 giây (`seg_%04d.ts`) + `master.m3u8` sẵn sàng phát trên `HlsVideoPlayer`.
4. **Timeout & Dọn dẹp:** Toàn bộ quá trình thao tác trong `tempfile.TemporaryDirectory`, tự động dọn file tạm ngay cả khi `VideoProcessingTimeoutError` xảy ra.
