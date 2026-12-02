# VYRO CAMERA ↔ MEDIA SERVICE INTEGRATION (PROMPT 06 + 07)

## 1. Luồng tích hợp chuẩn (`CameraUploadAdapter`)
Camera Studio tuyệt đối **không** dùng URL `blob:` để đăng bài và **không** tự tải lên máy chủ trước khi người dùng xác nhận:

1. **Photo Flow**: `Mở Camera` -> `Chụp ảnh (WebP/JPEG)` -> `MediaPreviewModal` -> Người dùng bấm **Xác nhận & Tải lên Media** -> `CameraUploadAdapter.uploadCapturedMedia()` -> Media Status `READY` -> **Đăng bài trên Create Post** (`/create` qua `setCreateHandoff`).
2. **Video Flow**: `Mở Camera` -> `Quay Video (Canvas + Audio)` -> `Dừng` -> `MediaPreviewModal` -> Người dùng bấm **Xác nhận & Tải lên Media** -> `CameraUploadAdapter.uploadCapturedMedia()` -> Media Processing (`QUEUED -> PROCESSING -> READY`) -> **Đăng bài trên Create Post**.

## 2. Hợp đồng API sử dụng lại từ Prompt 06
- `POST /api/v1/media/upload/initiate`: Khởi tạo phiên upload vào Quarantine Bucket, trả về `media_id`, `chunk_size_bytes`, `upload_urls`.
- `PUT /api/v1/media/uploads/{media_id}/chunks/{part}` (hoặc S3 presigned URL + `PATCH /parts`).
- `POST /api/v1/media/uploads/{media_id}/complete`: Ghép file và xếp hàng xử lý.
- `GET /api/v1/media/{media_id}/status`: Poll tiến trình xử lý, dừng ngay khi `READY`, `FAILED`, hoặc `REJECTED`.
- `POST /api/v1/media/{media_id}/multipart/abort`: Gọi hủy phiên upload an toàn khi người dùng bấm **Hủy tải lên**.

## 3. Chuyển giao sang Create Post & Sẵn sàng cho Video Editor (Prompt 08)
- `setCreateHandoff({ mediaId, kind, name, previewUrl })` ghi thông tin media đã đạt `READY` vào `sessionStorage` để `/create` nhận ngay một thẻ `UploadManager` ở trạng thái `READY (100%)`.
- Các clip quay từ Camera Studio còn lưu tạm kèm metadata (`width`, `height`, `aspectRatio`, `durationMs`, `filterId`, `blob`) trong IndexedDB (`CameraSessionManager`) để Prompt 08 (Video Editor) có thể đọc và đưa vào timeline dựng nhiều track.
