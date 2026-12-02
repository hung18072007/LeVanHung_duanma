# VYRO SOCIAL — CDN DELIVERY SERVICE

## 1. Phân phối Public vs Private (`modules/media_pipeline/cdn.py`)
- **Public Media (`visibility="PUBLIC"`):**
  - Mọi variant sử dụng tên/thư mục bất biến (`media/{owner_id}/{media_id}/...`) đi kèm `Cache-Control: public, max-age=31536000, immutable`.
  - Domain phân phối đọc từ biến môi trường `CDN_PUBLIC_BASE_URL` (Cloudflare CDN / MinIO / Local API fallback `/api/v1/media/files/...`).
- **Private Media (`visibility="PRIVATE"`):**
  - Không ghi `public_url` vào bảng `media_assets`.
  - Khi gọi `GET /api/v1/media/{media_id}/delivery`, hệ thống kiểm tra quyền sở hữu và cấp:
    - Presigned URL có hạn **300 giây** (`S3`) hoặc endpoint `/api/v1/media/{media_id}/private/{variant}` có auth (`local`).
    - Header bắt buộc `Cache-Control: private, no-store, max-age=0` để CDN/proxy không bao giờ cache nhầm dữ liệu riêng tư.
- **Quarantine Media:** Tuyệt đối không có delivery URL; mọi yêu cầu truy cập công khai đều trả `404` / `403`.
