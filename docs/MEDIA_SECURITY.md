# VYRO SOCIAL — MEDIA SECURITY & MALWARE SCANNING

## 1. Kiểm tra file nhiều lớp (`validation.py`)
1. **Before Upload:** Kiểm tra JWT, whitelist MIME, giới hạn dung lượng theo cấu hình (`SystemConfigService`), hạn mức 5GB/ngày và giới hạn concurrent uploads.
2. **Magic Bytes Inspection:** Không tin `declared_mime` hoặc tên file client gửi; kiểm tra header nhị phân (`FF D8 FF` JPEG, `89 50 4E 47` PNG, `RIFF....WEBP`, `ftyp` MP4/MOV, `1A 45 DF A3` WebM). Tệp `DOCUMENT` chặn header HTML/SVG/PE/ELF (`<`, `MZ`, `\x7fELF`).
3. **Decode & Resource Guard:** Pillow `MAX_IMAGE_PIXELS = 40_000_000`; FFprobe/FFmpeg chạy với `-protocol_whitelist file`, argument list không shell injection, và timeout cố định.

## 2. Malware Scanning (ClamAV Interface)
- Hàm `scan_file_for_malware(file_path)` kết nối `CLAMAV_HOST:CLAMAV_PORT` qua `zINSTREAM` (đọc stream 64KB chunks, không load full file vào RAM).
- **Trạng thái rõ ràng (`scan_status`):**
  - `CLEAN`: Quét thành công và không phát hiện mã độc.
  - `INFECTED`: Từ chối (`status = REJECTED`), xóa ngay khỏi Quarantine.
  - `ERROR`: Khi scanner lỗi hoặc `MEDIA_FAIL_CLOSED_ON_MISSING_SCANNER=true` nhưng không có scanner -> chuyển `FAILED`, **không tự động công khai**.
  - `SKIPPED_UNAVAILABLE`: Khi dev không cấu hình `CLAMAV_HOST` và `fail_closed=false` (ghi nhận trung thực là chưa quét ClamAV).

## 3. Protection Against Abuse
- Tên file được làm sạch (`_sanitize_filename`), storage key luôn do server sinh (`raw/{owner_id}/{media_id}/...`), không chấp nhận path traversal `..`.
- Xóa media bị chặn (`409 MEDIA_IN_USE`) nếu đang gắn vào bài viết chưa xóa.
- State machine cấm mọi chuyển đổi từ `FAILED` / `REJECTED` / `DELETED` về `READY`.
