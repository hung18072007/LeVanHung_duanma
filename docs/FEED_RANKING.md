# VYRO SOCIAL — FEED RANKING ENGINE (MVP)

## 1. Kiến trúc tách biệt (`modules/social_feed/ranking.py`)
Hệ thống tách riêng bộ tính điểm tại `ranking.py` để giữ cấu hình trọng số tập trung (`RankingWeights`) và sẵn sàng hoán đổi sang mô hình AI/ML ranking (`recommendations/service.py` Two-Tower) mà không thay đổi contract API `/api/v1/feed/*`.

> **Lưu ý:** Thuật toán trên `/api/v1/feed/for-you` là **MVP Heuristic Configurable Ranking** (dựa trên trọng số tín hiệu thực trong DB), không phải mô hình Deep Learning offline; tab `AI Gợi ý` sử dụng `GET /api/v1/recommendations/for-you`.

## 2. Công thức tín hiệu & Trọng số tập trung
Trong `RankingWeights`:
- **`recency_weight` (0.25):** Ưu tiên bài mới đăng theo hàm suy giảm thời gian `100 / (1 + age_hours / 6)`.
- **`engagement_weight` (0.30):** Điểm tương tác tổng hợp `(views*0.2 + likes*2 + comments*3.5 + shares*4 + bookmarks*3 + 10) / (age_hours + 2)^1.25`.
- **`relationship_weight` (0.20):** Tăng điểm mạnh cho tác giả người xem đang theo dõi.
- **`interest_weight` (0.15):** Khớp `#hashtag` từ bài người xem từng thích và định dạng nội dung (`VIDEO`/`IMAGE`/`TEXT`/`MIXED`) người xem hay xem.
- **`quality_weight` (0.10):** Kiểm tra trạng thái kiểm duyệt (`APPROVED`) và độ đầy đủ nội dung.
- **Modifiers:**
  - `unseen_boost (1.25x)`: Ưu tiên bài người xem chưa từng xem.
  - `self_post_multiplier (0.75x)`: Hạn chế bài của chính người xem xuất hiện dày đặc.
  - `consecutive_author_penalty (0.45x)`: `apply_author_diversity()` giảm điểm nếu lặp cùng một tác giả liên tiếp trên trang feed.

## 3. Cursor Pagination
- `GET /api/v1/feed/for-you` dùng cursor base64 `(engagement_score, id)` giúp phân trang ổn định, không lặp bài khi tải trang tiếp theo (`next_cursor`, `has_more`).
- `GET /api/v1/feed/following` dùng cursor base64 `(published_at, id)` trả về bài viết mới nhất từ người đang theo dõi và chính người dùng.
