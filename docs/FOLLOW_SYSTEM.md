# VYRO SOCIAL — FOLLOW SYSTEM & SOCIAL GRAPH

## 1. Bảng dữ liệu (`users_auth/models.py`)
- **`user_follows`**:
  - `(follower_id, following_id)` Composite Primary Key chống follow trùng ở tầng DB.
  - `status`: `ACCEPTED` (mặc định) hoặc `PENDING` (khi tài khoản đích bật `is_private_account = True`).
- **`user_blocks`**: Quan hệ chặn 2 chiều. Khi user A chặn B (hoặc ngược lại), toàn bộ quan hệ `user_follows` giữa 2 bên tự động bị xóa và cập nhật `followers_count` / `following_count`.

## 2. API Endpoints (`users_auth/router.py`)
- `POST /api/v1/users/{user_id}/follow`: Theo dõi (chống tự theo dõi `CANNOT_FOLLOW_SELF`, chống chặn `BLOCKED_RELATION`, idempotent khi gửi trùng, rate limit 60 req/phút).
- `DELETE /api/v1/users/{user_id}/follow`: Bỏ theo dõi (an toàn không giảm âm).
- `GET /api/v1/users/{user_id}/followers?limit=20&offset=0`: Danh sách người theo dõi (ẩn nếu blocked hoặc tài khoản riêng tư mà người xem chưa được duyệt).
- `GET /api/v1/users/{user_id}/following?limit=20&offset=0`: Danh sách đang theo dõi (tôn trọng privacy & block).
- `GET /api/v1/users/{user_id}/follow-status`: Trả về `following_status`, `is_followed_by`, `followers_count`, `following_count`.
- `GET /api/v1/users/suggestions?limit=6`: Gợi ý tài khoản thực từ PostgreSQL/SQLite, tự động loại trừ chính mình, danh sách đã follow và danh sách bị chặn.
- `GET /api/v1/users/me/follow-requests` & `POST .../approve|reject`: Duyệt hoặc từ chối yêu cầu theo dõi với tài khoản riêng tư.
