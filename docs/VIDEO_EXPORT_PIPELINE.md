# VYRO VIDEO EXPORT PIPELINE

## 1. Kiến trúc Export Bất đồng bộ (Server MP4)
Không bao giờ chạy FFmpeg đồng bộ trong HTTP request:

1. Frontend gọi `POST /api/v1/video-projects/{project_id}/exports` với `resolution` (`720p`/`1080p`), `fps` (`30`/`60`), `quality` (`standard`/`high`), `filename`.
2. Backend (`StudioService.create_export`) kiểm tra ownership dự án, giới hạn rate limit (`10/giờ`), giới hạn tối đa **2 export đang chạy đồng thời / user**, kiểm tra quyền sở hữu mọi `source_media_id` trên timeline, và tạo bản ghi `VideoExport` (`QUEUED`) cùng `MediaAsset` đích (`PROCESSING`).
3. Background task / ARQ worker (`render_video_export_job` tại [`arq_worker.py`](file:///d:/D%E1%BB%AF%20Li%E1%BB%87u%20C/Untitled/vyro-social/apps/api/src/workers/arq_worker.py)) thực thi `run_video_export()` tại [`renderer.py`](file:///d:/D%E1%BB%AF%20Li%E1%BB%87u%20C/Untitled/vyro-social/apps/api/src/modules/studio/renderer.py):
   - `QUEUED` → `VALIDATING` → kiểm tra nhị phân FFmpeg bằng `resolve_ffmpeg_bin()`.
   - `PROCESSING`: Tải từng asset nguồn từ `StorageAdapter` (Local hoặc MinIO/S3) vào `TemporaryDirectory`, chạy FFmpeg theo danh sách đối số an toàn (`-protocol_whitelist file`, `-threads`, `timeout` từ Config) để trim, ép tốc độ video (`setpts`) + audio (`atempo`), crop/pad theo tỷ lệ khung hình, chỉnh màu (`eq`), filter preset, `fade` transition, và ghép concat (`+faststart`), mix track audio nếu có.
   - `UPLOADING`: Đưa MP4 và thumbnail JPG lên `StorageAdapter` (public bucket) và hoàn tất `MediaAsset` (`READY`).
   - `COMPLETED` (`progress = 100`) hoặc dừng sạch nếu nhận trạng thái `CANCELED`.

## 2. Xử lý trung thực khi thiếu FFmpeg (Fallback & Diagnostic)
- Trên máy phát triển Windows local chưa cài `ffmpeg` trên `PATH`, `run_video_export()` **không giả lập tiến độ hoặc trả tệp rỗng**, mà chuyển trạng thái job về `FAILED`, ghi rõ lỗi `ffmpeg_not_installed` kèm hướng dẫn dùng Docker Compose (`infra/docker/docker-compose.yml` đã cài `ffmpeg` trong `api.Dockerfile`), và đánh dấu placeholder media là `FAILED`.
- Người dùng vẫn có lựa chọn **Xuất thử trên trình duyệt** (`browser-export.ts`) tách biệt hoàn toàn để render Canvas + `MediaRecorder` và upload kết quả lên Media Service.

## 3. Hạn chế chuyển cảnh Server vs Preview
- Server FFmpeg hiện hỗ trợ trực tiếp `fade` và `dissolve` qua video filter trên từng phân đoạn.
- Các hiệu ứng `slide_left`, `slide_right`, `zoom`, `wipe` hiện mới hiển thị ở **Realtime Preview** và được cảnh báo rõ trong `ExportDialog` trước khi xuất MP4 trên server (sẽ nâng cấp bằng `xfade` multi-input graph ở giai đoạn scale tiếp theo).
