# VYRO SOCIAL — MEDIA UPLOAD & MULTIPART RESUMABLE FLOW

## 1. Luồng Upload Chuẩn
1. **Khởi tạo:** Client gọi `POST /api/v1/media/upload/initiate` (hoặc `/uploads/init`) kèm `media_kind`, `filename`, `declared_mime`, `size_bytes`, `visibility`.
2. **Kiểm tra trước cấp URL:** Backend kiểm tra Auth, MIME cho phép, giới hạn dung lượng (`SystemConfigService`), quota 5GB/ngày và giới hạn concurrent uploads.
3. **Cấp URL tạm thời:**
   - Khi `STORAGE_BACKEND=s3`: trả `upload_method="multipart_presigned"` kèm Presigned `upload_part` URLs trực tiếp vào `vyro-quarantine`.
   - Khi `STORAGE_BACKEND=local`: trả `upload_method="local_chunk"` trỏ tới `/api/v1/media/uploads/{media_id}/chunks/{part_number}`.
4. **Checkpoint & Resume:** Client tải từng chunk 5MB, có thể tạm dừng/khôi phục qua `GET /api/v1/media/{media_id}/multipart/parts` (hoặc `/uploads/{media_id}/resume`).
5. **Hoàn tất / Hủy:**
   - `POST /api/v1/media/{media_id}/multipart/complete` (hoặc `/complete`): kiểm tra đủ part, ghép object trong quarantine, xác minh `object_exists`, đưa job vào queue (`202 Accepted`).
   - `POST /api/v1/media/{media_id}/multipart/abort`: hủy upload session, xóa sạch các chunk đang dở và đánh dấu `DELETED`.

## 2. Frontend Upload UX (`/create`)
- **`MediaPicker`:** Validate định dạng, dung lượng và số lượng slot trước khi tạo request.
- **`UploadManager`:** Hiển thị progress bar, kích thước file, thumbnail/video preview (không tự phát tiếng), sắp xếp thứ tự ảnh, Retry khi rớt mạng và Abort phiên upload.
