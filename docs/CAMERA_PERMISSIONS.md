# VYRO CAMERA PERMISSIONS & PRIVACY

## 1. Nguyên tắc xin quyền
- **Không tự động mở camera**: Trang `/camera` khởi động ở trạng thái `IDLE_PERMISSION`. Stream chỉ được yêu cầu sau khi người dùng chủ động nhấn **Mở Camera ngay**.
- **Tối thiểu quyền (Least Privilege)**:
  - Chế độ `PHOTO`: Chỉ gọi `getUserMedia({ video: ..., audio: false })`, tuyệt đối không xin quyền Microphone.
  - Chế độ `VIDEO` / `QUICK` (khi bật thu âm): Gọi `getUserMedia({ video: ..., audio: ... })`.
  - Khi người dùng chuyển từ `VIDEO` về `PHOTO` trong lúc camera đang bật, stream được cấp lại không chứa track audio để tắt chỉ báo micro của trình duyệt.

## 2. Xử lý lỗi & Fallback
| Mã lỗi DOM | Phân loại VYRO | Hành vi hệ thống |
|---|---|---|
| `NotAllowedError` / `PermissionDeniedError` | `PERMISSION_DENIED` | Giải thích cách mở quyền tại biểu tượng ổ khóa trên thanh địa chỉ + nút Thử lại. |
| `NotFoundError` (`camera`) | `NO_CAMERA` | Báo không tìm thấy camera và cung cấp nút chuyển sang `/create` chọn tệp từ thiết bị. |
| `NotFoundError` (`microphone`) | `NO_MICROPHONE` | Tự động fallback sang quay video **không có âm thanh** và hiển thị thông báo rõ ràng. |
| `NotReadableError` / `TrackStartError` | `DEVICE_IN_USE` | Cảnh báo camera đang được app khác sử dụng (Zoom, Meet, OBS...). |
| `OverconstrainedError` | `OVERCONSTRAINED` | Tự động thử lại bằng constraint mặc định `facingMode: { ideal }`. |
| `SecurityError` / Non-HTTPS | `INSECURE_CONTEXT` | Yêu cầu HTTPS hoặc `localhost` / `127.0.0.1` theo quy định bảo mật MediaDevices. |

## 3. Quyền riêng tư & Dọn tài nguyên
- Mọi track audio/video đều bị gọi `track.stop()` khi đóng trang (`useEffect` cleanup + sự kiện `pagehide`).
- Dữ liệu chụp/quay chỉ tồn tại trong RAM/IndexedDB cục bộ (có nút **Xóa** / **Xóa hết** và trần 120MB) cho tới khi người dùng bấm **Xác nhận & Tải lên Media**.
- Không ghi dữ liệu video/blob vào `localStorage` hoặc server log.
