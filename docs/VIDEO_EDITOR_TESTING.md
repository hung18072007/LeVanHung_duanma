# VYRO VIDEO EDITOR — TESTING STRATEGY & EXECUTION

## 1. Backend Integration & Security Tests (`apps/api/tests/test_prompt08_video_editor.py`)
Kiểm thử toàn bộ API trên FastAPI + SQLAlchemy Async + SQLite/PostgreSQL:
- **Project CRUD & Ownership (Anti-IDOR)**: Tạo dự án, gắn asset thuộc sở hữu, lưu timeline, kiểm tra User khác bị chặn `403 Forbidden` trên toàn bộ endpoint `GET/PATCH/DELETE/timeline/assets/duplicate/export`.
- **Duplicate & Cleanup**: Nhân bản dự án sao chép đúng danh sách `video_project_assets` và reset trạng thái render.
- **Export Lifecycle & Honest Fallback**:
  - Khởi tạo `VideoExport` (`202 QUEUED`), sanitize tên file.
  - Khi `resolve_ffmpeg_bin()` trả `None`: `run_video_export()` chuyển job thành `FAILED` với lỗi `ffmpeg_not_installed`, không giả lập `COMPLETED`.
  - Khi có `ffmpeg` (mocked subprocess output MP4): hoàn tất `COMPLETED (100%)`, đánh dấu `MediaAsset READY`, và `GET /video-exports/{id}/download` trả về đúng stream MP4.
  - Hủy job qua `POST /video-exports/{id}/cancel` (`CANCELED`).

Chạy Backend suite:
```powershell
cd vyro-social/apps/api
$env:DATABASE_URL="sqlite+aiosqlite:///./vyro_local.db"
$env:PYTHONPATH="src"
.\.venv\Scripts\pytest.exe -v
```

## 2. Frontend Engine & Component Tests (`apps/web/tests/video-editor.test.mjs`)
- **Timeline Engine**: `addClipToTimeline`, `splitClipAtPlayhead` (giữ nguyên `sourceDurationMs`), `updateClipSpeed` (`2x`), `sourceTimeFromTimeline`, `trimClipStart`, `trimClipEnd`, `computeMagneticSnapMs`, `reorderClipsOnTrack`, `replaceClipMedia`.
- **Undo/Redo History**: `createHistory`, `pushHistory`, `undoHistory`, `redoHistory`, `serializeTimelineToApi`/`deserializeTimelineFromApi`.
- **SRT Parser**: `parseSrtSubtitles` chuyển đổi SRT sang `SUBTITLE` overlays đúng `startMs`/`endMs`.
- **Preview Engine**: `resolveActiveVideoClipsAt`, `resolveActiveOverlaysAt` (fade animation), `computeAudioVolumeAt` (`fadeInMs`).
- **Structure Integrity**: Kiểm tra đủ route `/studio/video-editor`, `/studio/video`, các component UI, và tích hợp từ `CameraStudio`.

Chạy Frontend suite:
```powershell
cd vyro-social/apps/web
node --test tests/auth.test.mjs tests/social-feed.test.mjs tests/media-pipeline.test.mjs tests/camera-studio.test.mjs tests/video-editor.test.mjs
npm run typecheck
npm run lint
npm run build
```
