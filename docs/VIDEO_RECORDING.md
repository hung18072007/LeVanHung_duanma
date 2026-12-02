# VYRO VIDEO RECORDING SYSTEM

## 1. Cơ chế quay hình (`VideoRecordingService`)
- Nguồn hình ảnh lấy trực tiếp từ `canvas.captureStream(fps)` (`fps = 30`) để toàn bộ bộ lọc màu, ánh sáng, hiệu ứng vignette/grain và crop tỷ lệ (`9:16`, `1:1`, `4:3`, `16:9`) được ghi nhận đúng như khi xem trước.
- Âm thanh ghép track microphone từ `CameraStreamService` (nếu có quyền audio).

## 2. Chọn Codec & MIME Type an toàn
Hàm `selectSupportedRecordingMime()` kiểm tra lần lượt bằng `MediaRecorder.isTypeSupported()`:
1. `video/mp4;codecs=avc1.42E01E,mp4a.40.2` (ưu tiên Safari / thiết bị iOS / Apple)
2. `video/mp4`
3. `video/webm;codecs=vp9,opus` (ưu tiên Chrome / Edge chất lượng cao)
4. `video/webm;codecs=vp8,opus`
5. `video/webm;codecs=vp8`
6. `video/webm`

Không bao giờ hardcode duy nhất `video/webm`. Video sau khi upload sẽ được Prompt 06 Video Processing Pipeline (`ffmpeg`) chuyển mã đồng bộ sang MP4 H.264 / HLS.

## 3. Pause / Resume & Giới hạn an toàn bộ nhớ
- Sử dụng `recorder.start(1000)` (timeslice 1 giây) để thu chunk từng phần và theo dõi dung lượng theo thời gian thực.
- Hiển thị `RecordingTimer` (`MM:SS / max` + dung lượng ước tính MB + trạng thái `Tạm dừng`).
- Hỗ trợ `pause()` / `resume()` khi `MediaRecorder.prototype.pause` khả dụng.
- **Giới hạn bắt buộc**:
  - Thời lượng tối đa cấu hình trong Settings (`15s`, `30s`, `60s`, `120s`, `180s`; riêng Quick Capture giới hạn nhanh `15s`).
  - Dung lượng trần mặc định `100 MB` (cấu hình tối đa `250 MB`).
  - Chạm ngưỡng thời lượng hoặc dung lượng sẽ tự động dừng ghi (`onAutoStop`) và chuyển sang màn hình preview.
