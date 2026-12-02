# VYRO REALTIME FILTERS & EFFECTS ENGINE

## 1. Danh mục Filter (`filter-catalog.ts`)
Hệ thống định nghĩa bộ lọc theo cấu trúc JSON (`FilterPreset`) với `id`, `name`, `category`, `description`, `preview`, `intensity`, `supported_modes`, `configuration`, `is_enabled`:

- **Nhóm Màu sắc (`color`)**: `original`, `warm`, `cool`, `vintage`, `cinema`, `retro`, `soft`, `bright`, `contrast`, `bw`.
- **Nhóm Ánh sáng (`lighting`)**: `soft_light`, `natural_light`, `warm_skin` (điều chỉnh ánh sáng Canvas trung thực, không gắn nhãn AI giả lập).
- **Nhóm Sáng tạo (`creative`)**: `dreamy`, `film_grain`, `glow`, `soft_blur_bg` (làm dịu/tập trung trung tâm bằng radial gradient mask), `vignette`, `color_tint`.
- **Custom Presets**: Hỗ trợ nạp thêm preset cấu hình qua JSON thông qua `FilterCatalogService.parseCustomPresetJson()`.

## 2. Cơ chế render Realtime (`filter-engine.ts`)
- Mỗi khung hình từ `<video>` được vẽ lên `<canvas>` theo tỷ lệ center-crop chuẩn xác (`computeAspectCrop`).
- `CameraFilterService.buildCssFilter()` nội suy tuyến tính độ sáng, tương phản, bão hòa, sepia, grayscale, hue-rotate theo `intensity` (0–100%) kết hợp thanh chỉnh tay **Ánh sáng** (`brightness`, `contrast`, `saturation`).
- `CameraEffectService.applyCanvasOverlays()` vẽ trực tiếp hiệu ứng **Tint**, **Glow**, **Vignette**, **Film Grain**, và **Soft Edge** lên Canvas 2D — đảm bảo thứ người dùng thấy trên preview trùng khớp với ảnh chụp (`toBlob`) và video quay (`captureStream`).

## 3. Khả năng mở rộng WebGL2 / OffscreenCanvas
- `CameraDeviceService.inspectCapabilities()` tự động kiểm tra hỗ trợ `WebGL2` và `OffscreenCanvas` của trình duyệt để sẵn sàng nâng cấp shader nặng hơn hoặc chuyển xử lý sang Worker mà không làm gãy fallback Canvas 2D.
