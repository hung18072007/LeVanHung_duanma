# VYRO VIDEO EDITOR STUDIO — ARCHITECTURE

## 1. Tổng quan kiến trúc
VYRO Video Editor Studio (`/studio/video-editor` và route tương thích `/studio/video`) được xây dựng theo kiến trúc phân lớp tách biệt **Timeline State Engine**, **Realtime Preview Controller**, **Export Pipeline** và **React UI Workspace**:

- **Timeline Engine (`apps/web/src/lib/video-editor/timeline-engine.ts`)**: Lớp logic thuần TypeScript độc lập hoàn toàn với UI. Quản lý các track `video-main`, `video-overlay` (PIP), `overlay-text` (Text/Subtitle/Sticker), `overlay-effects`, và `audio-main`; cung cấp đầy đủ thao tác add, remove, move, snap, trim start/end, split (bảo toàn `sourceStartMs/sourceEndMs` không sửa source gốc), duplicate, reorder, replace media, tính thời lượng theo tốc độ `0.25x..4x`, parser `.SRT`, và `HistoryStack` 50 bước Undo/Redo.
- **Preview Engine (`apps/web/src/lib/video-editor/preview-engine.ts`)**: Tính khung hình hoạt động theo playhead `ms`, tính transition (`fade`, `dissolve`, `slide_left`, `slide_right`, `zoom`, `wipe`), text animation (`fade_in`, `fade_out`, `slide_in`, `slide_out`, `zoom_in`, `zoom_out`, `pop_up`), đồng bộ bộ lọc từ `FilterCatalogService` (Camera Studio), và envelope âm lượng (`fadeInMs`/`fadeOutMs`/`muted`).
- **Workspace UI (`apps/web/src/components/video-editor/`)**:
  - `EditorTopBar`: Đổi tên dự án, trạng thái lưu (`Đã lưu`/`Đang lưu...`/`Lỗi lưu`), quản lý dự án (Create/Open/Duplicate/Delete), Undo/Redo, Export.
  - `MediaLibrary`: 7 tab (Media, Audio, Chữ, Sticker, Hiệu ứng, Chuyển cảnh, Bộ lọc), hỗ trợ kéo thả file từ thiết bị, chọn Media VYRO đã upload (`/users/me/media`), và nhập trực tiếp clip từ Camera Studio (`CameraSessionManager`).
  - `PreviewCanvas`: Đồng bộ playback `requestAnimationFrame`, prev/next frame, zoom, tỷ lệ `9:16 | 16:9 | 1:1 | 4:5 | 3:4`.
  - `Timeline`, `TimelineTrack`, `TimelineClip`, `Playhead`: Thước thời gian, scrub playhead, pointer drag-move có snap, kéo 2 đầu clip để trim, nút tách đôi `S`, zoom `0.5x–3x`.
  - `PropertiesPanel`, `TextEditorPanel`, `AudioPanel`, `EffectsPanel`: Bảng thuộc tính động theo đúng đối tượng đang chọn.

## 2. Backend & Storage (`apps/api/src/modules/studio/`)
- Mở rộng bảng `editor_projects` (`description`, `canvas_width`, `canvas_height`, `fps`, `duration_ms`) và bổ sung `video_project_assets` + `video_exports` qua Alembic [`0011_phase7_video_editor_studio.py`](file:///d:/D%E1%BB%AF%20Li%E1%BB%87u%20C/Untitled/vyro-social/apps/api/alembic/versions/0011_phase7_video_editor_studio.py).
- Toàn bộ file media nặng lưu trên `StorageAdapter` (MinIO/S3 hoặc Local Public/Quarantine bucket) thông qua hệ thống Media Pipeline của Prompt 06 — **không** lưu file nhị phân trong PostgreSQL hay `localStorage`.
