# VYRO CAMERA BROWSER SUPPORT & KNOWN LIMITATIONS

## 1. Khả năng tương thích theo API trình duyệt

| Tính năng | API trình duyệt | Fallback khi không hỗ trợ |
|---|---|---|
| Live Camera | `navigator.mediaDevices.getUserMedia` | Hiện màn hình báo lỗi rõ ràng + nút chuyển sang Upload file tại `/create`. |
| Liệt kê & chọn Camera | `navigator.mediaDevices.enumerateDevices` | Dùng nút đổi camera trước/sau qua `facingMode`. |
| Quay Video | `MediaRecorder` + `MediaRecorder.isTypeSupported()` | Chọn luân phiên MP4/WebM; báo lỗi rõ nếu trình duyệt thiếu `MediaRecorder`. |
| Tạm dừng khi quay | `MediaRecorder.prototype.pause` / `resume` | Tự động ẩn nút Pause, chỉ hiển thị Stop. |
| Đèn Flash (Torch) | `MediaStreamTrack.getCapabilities().torch` | Ẩn nút Torch trên thiết bị không hỗ trợ (camera trước vẫn dùng screen-flash). |
| Zoom phần cứng | `MediaStreamTrack.getCapabilities().zoom` | Ẩn thanh trượt zoom phần cứng, không giả lập zoom quang học. |
| Bộ lọc Realtime | Canvas 2D `ctx.filter` + gradient overlays | Cảnh báo nếu context 2D không sẵn sàng; kiểm tra trước `WebGL2`/`OffscreenCanvas`. |

## 2. Lưu ý thiết bị & Hệ điều hành
- **HTTPS Requirement**: Camera WebRTC chỉ hoạt động trên HTTPS hoặc `http://localhost` / `http://127.0.0.1`.
- **Desktop / Chrome / Edge**: Hỗ trợ đầy đủ chụp WebP/JPEG, quay `video/webm` (`vp9/vp8`), đổi nhiều webcam USB/ảo, `pause/resume`.
- **Safari iOS / Android Mobile**: Chưa kiểm thử trực tiếp trên phần cứng di động thật trong môi trường build Windows; Safari/iOS ưu tiên nhánh MIME `video/mp4` qua `MediaRecorder.isTypeSupported()`. Nếu thiếu `ctx.filter` trên phiên bản Safari cũ, ảnh/video vẫn quay và chụp bình thường ở mức màu gốc.

## 3. Hướng dẫn chạy & kiểm thử thủ công
1. Khởi động Backend (`uvicorn main:app --host 127.0.0.1 --port 8000`) và Frontend (`npm run start -- --hostname 127.0.0.1 --port 3000`).
2. Đăng nhập tài khoản VYRO trên `/login`.
3. Truy cập `http://127.0.0.1:3000/camera` -> nhấn **Mở Camera ngay** -> thử đổi bộ lọc, chụp ảnh hoặc quay video -> xem trước -> nhấn **Xác nhận & Tải lên Media** -> chuyển sang `/create` đăng bài.
4. Với test tự động (không cần webcam vật lý): `cd vyro-social/apps/web && node --test tests/camera-studio.test.mjs`.
