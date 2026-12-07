# VYRO Smart Discovery Engine

Tài liệu mô tả cách hệ thống khám phá (`/explore`, `/explore/tags/[tag]`, và Suggested Accounts) vận hành trên dữ liệu thực tế từ PostgreSQL/SQLite và Redis.

## 1. Luồng tải trang Khám phá (`/explore`)

Frontend (`apps/web/src/app/explore/page.tsx`) gọi song song:
- `GET /api/v1/explore?window={1h|6h|24h|7d}` → `ExploreRecommendationService.get_explore_bundle`
- `GET /api/v1/explore/trending?window={1h|6h|24h|7d}` → `TrendingEngine.compute_trending`

Gói dữ liệu trả về bao gồm:
1. **Trending Hashtags**: Tag có điểm tốc độ cao nhất trong cửa sổ thời gian (hoặc top hashtag hiện có nếu dữ liệu ít).
2. **Popular & Suggested Creators**: Danh sách nhà sáng tạo hoạt động nổi bật trong cửa sổ, có loại trừ tài khoản bị block/mute và hiển thị `creator_category`, `followers_count`, trạng thái follow hiện tại.
3. **Trending Videos & Posts**: Nội dung video ngắn và bài viết công khai đã qua lọc an toàn.
4. **Recommended Videos & Posts**: Luồng gợi ý cá nhân hóa kèm phân trang cursor (`next_cursor`, `has_more`).
5. **Recently Popular Fallback**: Danh sách bài viết công khai phổ biến gần đây khi kho dữ liệu mới hoặc cửa sổ thời gian ngắn.

## 2. Trang Hashtag Discovery (`/explore/tags/[tag]`)

Mỗi `#hashtag` có trang chuyên biệt tại `apps/web/src/app/explore/tags/[tag]/page.tsx`:
- Lấy thông tin chi tiết từ `GET /api/v1/hashtags/{tag}` (`posts_count`, `trend_score`, `is_trending`, trạng thái `is_following`).
- Tính **Related Hashtags** dựa trên các hashtag thường xuất hiện đồng thời trong cùng tập bài viết có chứa tag đó.
- Cho phép **Theo dõi / Bỏ theo dõi Hashtag** (`POST / DELETE /api/v1/hashtags/{tag}/follow`), lưu vào bảng `user_followed_hashtags` để tăng trọng số chủ đề trong gợi ý cá nhân.
- Hỗ trợ chuyển đổi chế độ sắp xếp bài viết `Nổi bật nhất` (`sort=top`) và `Mới nhất` (`sort=recent`).

## 3. Liên kết điều hướng toàn nền tảng

- Right Panel trong `AppShell.tsx` (`DefaultRightPanel`) gắn link các hashtag thịnh hành trực tiếp đến `/explore/tags/{tag}`.
- Mọi link cũ dạng `/explore?tag=xyz` được tự động chuyển hướng sang `/explore/tags/xyz` để giữ tính nhất quán trải nghiệm.
