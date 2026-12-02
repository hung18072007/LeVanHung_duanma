# VYRO SOCIAL — IMAGE PROCESSING PIPELINE

## 1. Bảo mật & Giải mã Ảnh (`image_service.py`)
- Bảo vệ bộ nhớ: Thiết lập `Image.MAX_IMAGE_PIXELS = 40_000_000` để chặn ảnh pixel flood / decompression bomb.
- Chuẩn hóa hướng xoay từ EXIF (`ImageOps.exif_transpose`) trước khi chuyển sang RGB/RGBA.
- Loại bỏ **100% metadata EXIF / GPS / thông tin thiết bị** khi lưu mới sang WebP.

## 2. Các Phiên Bản Biến Thể (`media_variants`)
- Không upscale ảnh nhỏ quá độ phân giải gốc, giữ đúng tỷ lệ `aspect_ratio`:
  - **`AVATAR`**: `webp` (256×256) và `thumbnail` (128×128).
  - **`COVER`**: `webp` (1500×500) và `thumbnail` (tỷ lệ tối đa 480px).
  - **`IMAGE` (bài viết):**
    - `large`: tối đa 2048px (WebP quality 90).
    - `medium`: tối đa 720px (tạo khi ảnh nguồn > 720px, WebP quality 86).
    - `thumbnail`: tối đa 480px (WebP quality 82).
    - `small`: tối đa 320px (WebP quality 80).
