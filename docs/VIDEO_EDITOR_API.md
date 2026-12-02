# VYRO VIDEO EDITOR API (`/api/v1`)

Mọi endpoint đều yêu cầu Bearer Access Token (`get_current_user`) và kiểm tra quyền sở hữu (`row.user_id == current_user.id`) chống IDOR. Response tuân theo chuẩn `ApiResponse` (`{ success, data, error }`).

## 1. Video Projects (`/api/v1/video-projects`)
- `POST /video-projects`: Tạo dự án mới (`title`, `aspect_ratio`, `canvas_width`, `canvas_height`, `fps`, `timeline_json`). Giới hạn rate limit `30/giờ`.
- `GET /video-projects`: Danh sách dự án của người dùng (mới nhất trước, tối đa 50).
- `GET /video-projects/{project_id}`: Chi tiết dự án. Trả `403 FORBIDDEN` nếu không phải chủ sở hữu.
- `PATCH /video-projects/{project_id}`: Cập nhật metadata hoặc `timeline_json`, tự động kiểm tra ownership của mọi `source_media_id` tham chiếu.
- `DELETE /video-projects/{project_id}`: Xóa dự án cùng các `video_project_assets` và `video_exports` liên quan (`CASCADE`).
- `POST /video-projects/{project_id}/duplicate`: Nhân bản dự án và danh sách `video_project_assets` sang bản nháp mới (`DRAFT`).

## 2. Timeline
- `GET /video-projects/{project_id}/timeline`: Trả `timeline_json` hiện tại của dự án.
- `PUT /video-projects/{project_id}/timeline`: Cập nhật toàn bộ `ProjectGraphPayload` (tổng thời lượng tối đa `180_000 ms`, `<= 30` video clips, `<= 15` audio clips, `<= 80` overlays), đồng bộ tính lại `duration_ms`.

## 3. Project Assets
- `POST /video-projects/{project_id}/assets`: Gắn `media_id` thuộc quyền sở hữu của user vào dự án (`VIDEO | IMAGE | AUDIO`).
- `GET /video-projects/{project_id}/assets`: Danh sách asset kèm `public_url`, `thumbnail_url`, `media_status`.
- `DELETE /video-projects/{project_id}/assets/{asset_id}`: Gỡ liên kết asset khỏi dự án (không xóa tệp gốc trên Media Service).

## 4. Video Exports
- `POST /video-projects/{project_id}/exports`: Khởi tạo job xuất MP4 (`resolution`: `720p|1080p`, `fps`: `30|60`, `quality`: `standard|high`, `filename`). Rate limit `10/giờ`, tối đa 2 job chạy song song / user. Trả `202 Accepted` (`QUEUED`).
- `GET /video-projects/{project_id}/exports`: Lịch sử export của dự án.
- `GET /video-exports/{export_id}`: Kiểm tra tiến trình (`QUEUED -> VALIDATING -> PROCESSING -> UPLOADING -> COMPLETED | FAILED | CANCELED`) và cờ `ffmpeg_available`.
- `POST /video-exports/{export_id}/cancel`: Hủy job đang chạy (`409` nếu đã kết thúc).
- `GET /video-exports/{export_id}/download`: Tải tệp MP4 (`FileResponse` ở Local Storage hoặc `RedirectResponse` tới S3 Presigned URL có hạn). Chỉ hoạt động khi `status == "COMPLETED"`.

> Các endpoint cũ `/api/v1/studio/templates` và `/api/v1/studio/projects` (Phase 2) vẫn được giữ nguyên tương thích.
