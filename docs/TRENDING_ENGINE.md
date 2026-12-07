# VYRO Trending Engine

Hệ thống phát hiện xu hướng (`apps/api/src/modules/discovery_search/trending.py`) tính toán nội dung, `#hashtag`, chủ đề và nhà sáng tạo nổi bật theo cửa sổ thời gian thực mà không tạo xu hướng giả.

## 1. Cửa sổ thời gian (Time Windows)

`TrendingEngine.compute_trending` hỗ trợ 4 khung thời gian:
- `1h` (1 giờ gần nhất)
- `6h` (6 giờ gần nhất)
- `24h` (24 giờ gần nhất — mặc định)
- `7d` (7 ngày gần nhất)

## 2. Công thức tính tốc độ tương tác & phân rã thời gian

Với mỗi bài viết công khai đã duyệt (`status="PUBLISHED"`, `moderation_status="APPROVED"`, `visibility="PUBLIC"`):

```text
vel_eng = likes_count * 2.0 + comments_count * 3.0 + bookmarks_count * 3.0 + shares_count * 4.0 + log1p(views_count) * 1.5
score = ((vel_eng + 1.0) / (age_hours + 1.0)^0.75) * spam_penalty * dup_penalty
```

## 3. Chống thao túng xu hướng (Anti-Spam & Anti-Duplication)

- **Kiểm tra Trust & Safety**: Truy vấn số lượng `SpamEvent` trong 72 giờ gần nhất của tác giả (`spam_penalty = 1.0 / (1.0 + spam_count * 0.75)`). Tài khoản có hành vi spam burst bị giảm mạnh trọng số trending.
- **Giảm điểm nội dung trùng lặp**: So khớp chữ ký chuẩn hóa 80 ký tự đầu của `caption`; các bài sao chép trùng lặp liên tiếp nhận hệ số `dup_penalty = 0.4`.
- **Snapshot quản trị**: Endpoint `GET /api/v1/admin/trending/analytics` lưu các ảnh chụp xu hướng (`trending_snapshots`) khi `has_sufficient_data=True`.

## 4. Xử lý trung thực khi dữ liệu còn ít (Cold-Start Fallback)

Khi số lượng bài viết công khai trong cửa sổ `< 3` (`has_sufficient_data = False`):
- Backend trả về `has_sufficient_data: false` và `label: "Phổ biến & Mới nhất"`.
- Frontend `/explore` hiển thị đúng nhãn `"Phổ biến & Mới nhất"` thay vì giả mạo huy hiệu xu hướng bùng nổ.
