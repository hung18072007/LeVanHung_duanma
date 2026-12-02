# VYRO CAMERA STUDIO — ARCHITECTURE

## 1. Mục tiêu & Nguyên tắc thiết kế
VYRO Camera Studio là module quay chụp trực tiếp trên nền tảng web (`/camera` và route tương thích `/studio/camera`), tách biệt sạch giữa **Camera/Media Capture Domain**, **Realtime Filter Engine**, và **UI Components**, đồng thời tái sử dụng hoàn toàn hệ thống Media Upload của Prompt 06.

Nguyên tắc cốt lõi:
- **Explicit User Action**: Không bao giờ tự khởi động camera khi mount trang; luôn bắt đầu ở `IDLE_PERMISSION`.
- **Single Source of Truth**: Cả ảnh chụp (`CameraCaptureService`) và video quay (`VideoRecordingService`) đều lấy dữ liệu từ cùng một pipeline render Canvas 2D đã áp bộ lọc và aspect-ratio crop.
- **Zero Upload Duplication**: Toàn bộ thao tác tải lên dùng `CameraUploadAdapter` gọi thẳng tới `/media/upload/initiate` -> `/media/uploads/{id}/chunks/{part}` -> `/media/uploads/{id}/complete` -> `/media/{id}/status`.

## 2. Cấu trúc Module

### 2.1 Services (`apps/web/src/lib/camera/`)
- `types.ts`: State machine (`CameraState`), `CameraMode` (`PHOTO | VIDEO | QUICK`), `FutureStoryDraftPlan`, `FilterPreset`, `CameraSettings`, `CapturedMediaItem`.
- `permission-service.ts` (`CameraPermissionService`): Kiểm tra HTTPS/localhost, `navigator.mediaDevices.getUserMedia`, phân loại lỗi (`PERMISSION_DENIED`, `NO_CAMERA`, `NO_MICROPHONE`, `DEVICE_IN_USE`, `OVERCONSTRAINED`, `INSECURE_CONTEXT`, `UNSUPPORTED_BROWSER`) và fallback video-only khi thiếu mic.
- `device-service.ts` (`CameraDeviceService`): `enumerateDevices()` phân tách `videoinput` / `audioinput` và đọc `track.getCapabilities()` (`torch`, `zoom`, `facingMode`, `MediaRecorder.pause`, `WebGL2`, `OffscreenCanvas`).
- `stream-service.ts` (`CameraStreamService`): Quản lý vòng đời `MediaStream` duy nhất, chuyển độ phân giải Low/Medium/High, fallback khi `OverconstrainedError`, điều khiển Torch và Hardware Zoom thực tế.
- `filter-catalog.ts` (`FilterCatalogService`): Danh mục JSON gồm Color (10 presets), Beauty/Lighting (3 presets), Creative (6 presets) và parser cho custom preset JSON.
- `filter-engine.ts` (`CameraFilterService`, `CameraEffectService`): Nội suy intensity 0–100%, kết hợp điều chỉnh Brightness/Contrast/Saturation, và vẽ hiệu ứng overlay (vignette, glow, film grain, color tint, soft edge blur) lên Canvas 2D.
- `capture-service.ts` (`CameraCaptureService`): Center-crop giữ chuẩn tỷ lệ `9:16`, `1:1`, `4:3`, `16:9` không kéo giãn hình, xuất `image/webp` hoặc `image/jpeg` (có fallback JPEG).
- `recording-service.ts` (`VideoRecordingService`): Chọn MIME qua `MediaRecorder.isTypeSupported()`, hỗ trợ `start/pause/resume/stop`, timeslice `1000ms` và tự động dừng khi chạm giới hạn thời lượng hoặc dung lượng.
- `settings-service.ts` (`CameraSettingsService`): Chuẩn hóa và lưu cấu hình UI không nhạy cảm (`aspectRatio`, `resolution`, `countdownSec`, `photoFormat`, `maxRecordingSec`).
- `session-manager.ts` (`CameraSessionManager`): Quản lý chuyển trạng thái `canTransitionCameraState`, dọn `URL.revokeObjectURL`, lưu nháp tạm trong IndexedDB với trần `12` tệp / `120 MB`.
- `upload-adapter.ts` (`CameraUploadAdapter`): Kết nối Media Pipeline Prompt 06, chống upload trùng lặp, hỗ trợ hủy qua `AbortController` + `/media/{id}/multipart/abort` và chuyển giao sang `/create` qua `setCreateHandoff`.

### 2.2 React Components (`apps/web/src/components/camera/`)
- `CameraStudio.tsx`: Điều phối state và cleanup phần cứng khi rời trang (`unmount` / `pagehide`).
- `CameraErrorBoundary.tsx`: Error boundary phục hồi an toàn.
- `CameraToolbar.tsx`: Back, Flash/Torch, Timer (Off/3s/5s/10s), Aspect ratio, Grid 3x3, Settings.
- `CameraPreview.tsx`: Live canvas, tap-to-focus indicator, countdown, màn hình xin quyền và fallback lỗi.
- `CameraModeSelector.tsx` & `CameraDeviceSelector.tsx`: Chuyển Photo / Video / Quick Capture (và badge Story Soon), đổi camera trước/sau, danh sách thiết bị, thanh Hardware Zoom.
- `CaptureButton.tsx` & `RecordingTimer.tsx`: Nút chụp/quay, nút Pause/Resume, timer đếm thời gian và ước lượng MB.
- `FilterPreview.tsx` & `FilterCarousel.tsx`: Bộ lọc theo danh mục, slider cường độ, slider ánh sáng.
- `CaptureGallery.tsx`, `MediaPreviewModal.tsx`, `CameraSettingsPanel.tsx`: Kho tạm trên phiên, modal xem trước có xác nhận upload rõ ràng, và bảng cấu hình.
