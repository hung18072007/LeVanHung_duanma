# VYRO Search & Discovery API Reference

Tất cả endpoint sử dụng envelope thống nhất `ApiResponse[T]` (`{ success, data, error, meta }`) tại prefix `/api/v1`.

## 1. Global Search & Suggestions

### `GET /api/v1/search`
Tìm kiếm thống nhất trên toàn nền tảng.

- **Query params**:
  - `q` (bắt buộc, 1–120 ký tự)
  - `type`: `all | users | creators | posts | videos | images | hashtags | comments` (mặc định `all`)
  - `sort`: `relevant | recent | viewed | liked` (mặc định `relevant`)
  - `verified_only`: `bool` (mặc định `false`)
  - `category`: `string` (lọc theo `creator_category`)
  - `days`: `int` (1–3650 ngày gần đây)
  - `cursor`: `string` (cursor phân trang)
  - `limit`: `int` (1–50, mặc định `15`)
- **Auth**: Tùy chọn (`get_optional_user`). Nếu đăng nhập sẽ tự áp dụng lọc Block/Mute/Private following và lưu `search_history`.
- **Rate limit**: `rl:search:{actor}` (90 requests / 60 giây).

### Endpoint chuyên biệt theo loại dữ liệu
- `GET /api/v1/search/users` — Lọc `q`, `verified_only`, `category`, `cursor`, `limit`.
- `GET /api/v1/search/posts` — Lọc `q`, `sort`, `days`, `cursor`, `limit`.
- `GET /api/v1/search/videos` — Lọc `q`, `sort`, `days`, `cursor`, `limit`.
- `GET /api/v1/search/hashtags` — Lọc `q`, `cursor`, `limit`.
- `GET /api/v1/search/comments` — Lọc `q`, `cursor`, `limit`.

### `GET /api/v1/search/suggestions`
Trả về gợi ý autocomplete gồm: `users`, `hashtags`, `recent_history` (chỉ của chính người dùng đang đăng nhập) và `popular_queries` (từ các truy vấn an toàn, không chứa PII).

- **Rate limit**: `rl:suggest:{actor}` (120 requests / 60 giây).

### `POST /api/v1/search/clicks`
Ghi nhận sự kiện click vào một mục kết quả (`USER`, `POST`, `VIDEO`, `IMAGE`, `HASHTAG`, `COMMENT`).

## 2. Lịch sử tìm kiếm riêng tư & Theo dõi Hashtag

- `GET /api/v1/users/me/search-history` — Lấy tối đa 20–50 mục lịch sử tìm kiếm của chính tài khoản đăng nhập (`401` nếu chưa đăng nhập).
- `DELETE /api/v1/users/me/search-history/{history_id}` — Xóa một mục lịch sử tìm kiếm thuộc về chính người dùng.
- `DELETE /api/v1/users/me/search-history` — Xóa toàn bộ lịch sử tìm kiếm của chính người dùng.
- `GET /api/v1/users/me/followed-hashtags` — Lấy danh sách `#hashtag` người dùng đang theo dõi.

## 3. Hashtag Discovery

- `GET /api/v1/hashtags/{tag}` — Trả về `HashtagDetailOut` (`posts_count`, `trend_score`, `is_trending`, `is_following`, `related_hashtags`).
- `GET /api/v1/hashtags/{tag}/posts?sort=top|recent&limit=24` — Lấy bài viết/video chứa `#tag` đã qua lọc an toàn và quyền xem.
- `POST /api/v1/hashtags/{tag}/follow` / `DELETE /api/v1/hashtags/{tag}/follow` — Theo dõi / bỏ theo dõi hashtag.

## 4. Explore, Trending & Personalization Controls

- `GET /api/v1/explore?window=1h|6h|24h|7d&cursor=&limit=12` — Gói tổng hợp `ExploreFeedOut` (`trending_videos`, `trending_hashtags`, `popular_creators`, `recommended_videos`, `recommended_posts`, `suggested_accounts`, `topics_for_you`, `recently_popular`).
- `GET /api/v1/explore/trending?window=1h|6h|24h|7d&limit=12` — Trả về `TrendingBundleOut` kèm `has_sufficient_data` và `label`.
- `GET /api/v1/explore/recommended?post_type=VIDEO|IMAGE|TEXT|MIXED&cursor=&limit=16` — Danh sách gợi ý có phân trang cursor (`next_cursor`, `has_more`).
- `GET /api/v1/explore/creators?limit=12` — Nhà sáng tạo phổ biến & phù hợp.
- `GET /api/v1/explore/topics?window=24h` — Chủ đề đang quan tâm.
- `GET /api/v1/users/me/interests` — Xem cấu hình chủ đề yêu thích/đã ẩn.
- `PATCH /api/v1/users/me/interests` — Cập nhật `preferred_topics`, `hidden_topics`, `language_preference` hoặc `reset: true`.
- `POST /api/v1/recommendations/{post_id}/feedback` — Gửi `NOT_INTERESTED`, `HIDE`, `HIDE_TOPIC` hoặc `MORE_LIKE_THIS`.

## 5. Admin Search & Trending Analytics

Yêu cầu role `MODERATOR`, `ADMIN` hoặc `SUPER_ADMIN` (`403` với tài khoản thường):

- `GET /api/v1/admin/search/analytics` — Thống kê tổng hợp `total_searches`, `unique_queries`, `popular_queries`, `zero_result_queries`, `total_clicks`, `click_through_rate`, `avg_latency_ms` (không trả PII).
- `GET /api/v1/admin/trending/analytics?window=24h` — Tính và lưu snapshot xu hướng thời gian thực cho bảng điều hành.
