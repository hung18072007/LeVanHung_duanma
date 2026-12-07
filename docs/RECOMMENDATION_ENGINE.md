# VYRO Recommendation Engine & User Controls

Hệ thống gợi ý nội dung trong `apps/api/src/modules/discovery_search/explore_recs.py` kế thừa vector embedding có sẵn từ module `recommendations` (`PostEmbedding`, `UserInterestProfile`, `embed_text`, `cosine_similarity`) và bổ sung cơ chế cá nhân hóa có kiểm soát cho người dùng.

## 1. Các tín hiệu sử dụng

- **Following & Creator Affinity** (`follow_aff`): Ưu tiên bài viết từ nhà sáng tạo mà người dùng đang theo dõi (`+0.16`).
- **Preferred Topics & Followed Hashtags** (`topic_aff`): Khớp chủ đề người dùng tự chọn trong `user_interests.preferred_topics_json` hoặc `#hashtag` đã theo dõi trong `user_followed_hashtags` (`+0.16`).
- **Semantic Vector Similarity** (`vec_sim`, `q_sim`): So sánh cosine similarity giữa `UserInterestProfile` / `search_history` gần nhất với `PostEmbedding` (`+0.10` và `+0.06`), chỉ dùng `UserInterestProfile` nếu `get_personalized_feed_allowed(viewer_id)` trả về `True`.
- **Quality Popularity & Recency**: `0.30 * pop + 0.22 * recency` với hàm logarit chuẩn hóa chống thổi phồng view/like.
- **Anti-Repeat Fatigue**: Kiểm tra `recommendation_impressions` trong 24 giờ gần nhất (`repeat_penalty = max(0.25, 1.0 - count * 0.25)`).

## 2. Cơ chế chống lặp & Đa dạng nội dung (Diversity Caps)

Sau khi sắp xếp theo điểm tổng hợp, `ExploreRecommendationService.get_recommended_posts` áp dụng ràng buộc phân phối:
- Tối đa **2 bài viết cùng tác giả** (`creator_counts[author_id] < 2`) trong nhóm ưu tiên đầu.
- Tối đa **3 bài viết cùng hashtag chính** (`tag_counts[primary_tag] < 3`).
- Các bài vượt ngưỡng được chuyển xuống phần sau (`deferred`) để đảm bảo bảng Khám phá đa dạng chủ đề và không spam một creator.

## 3. Quyền kiểm soát của người dùng (Feedback & Interest Reset)

Người dùng chủ động điều khiển đề xuất qua hai nhóm API:
1. **`GET / PATCH /api/v1/users/me/interests`**:
   - Cập nhật `preferred_topics`, `hidden_topics`, `language_preference`.
   - Gửi `reset: true` để xóa sạch `preferred_topics_json`, `hidden_topics_json`, `hidden_post_ids_json`, `hidden_creator_ids_json`.
2. **`POST /api/v1/recommendations/{post_id}/feedback`**:
   - `NOT_INTERESTED` / `HIDE`: Ẩn ngay `post_id` khỏi danh sách đề xuất và explore.
   - `HIDE_TOPIC`: Ẩn toàn bộ nội dung mang hashtag đó (tự suy ra hashtag đầu tiên của bài viết nếu `topic` trống).
   - `MORE_LIKE_THIS`: Tự động thêm tối đa 3 hashtag của bài viết vào `preferred_topics_json`.

Mọi thay đổi đều xóa cache cá nhân (`explore:u:{id}:*`, `recs:u:{id}:*`) ngay lập tức.
