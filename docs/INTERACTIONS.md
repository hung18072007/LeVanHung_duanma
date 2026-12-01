# VYRO SOCIAL — INTERACTIONS (LIKE, COMMENT, BOOKMARK, SHARE, VIEW, HASHTAG)

## 1. Like & Bookmark
- **Post Likes**: `POST / DELETE /api/v1/posts/{post_id}/like` (rate limit 120 req/phút), idempotent chống double-like và luôn chặn `likes_count >= 0`.
- **Likers List**: `GET /api/v1/posts/{post_id}/likes?limit=&offset=` kiểm tra quyền xem bài viết và ẩn tài khoản có quan hệ chặn.
- **Bookmarks**: `POST / DELETE /api/v1/posts/{post_id}/bookmark` và `GET /api/v1/users/me/bookmarks?limit=&offset=`. Danh sách đã lưu luôn tách biệt tuyệt đối theo `current_user.id`.

## 2. Comments 2 cấp
- `GET /api/v1/posts/{post_id}/comments?parent_id=&limit=&offset=` & `GET /api/v1/comments/{comment_id}/replies`: Trả bình luận gốc (ưu tiên ghim -> nhiều like -> mới nhất) hoặc danh sách phản hồi.
- `POST /api/v1/posts/{post_id}/comments`: Giới hạn 1000 ký tự, kiểm tra `allow_comments` và cài đặt quyền riêng tư `who_can_comment`, rate limit 60 req/phút.
- `PATCH /api/v1/comments/{comment_id}`: Chỉ chủ bình luận được chỉnh sửa, cập nhật `updated_at`.
- `DELETE /api/v1/comments/{comment_id}`: Chủ bình luận hoặc chủ bài viết được xóa (soft delete).
- `POST / DELETE /api/v1/comments/{comment_id}/like` & `POST /api/v1/comments/{comment_id}/pin`: Thích bình luận tách biệt với thích bài viết; chủ bài có quyền ghim bình luận gốc.

## 3. View Tracking & Share
- **Impression vs View vs Engagement**:
  - *Impression*: Bài viết xuất hiện trong response feed.
  - *View*: `POST /api/v1/posts/{post_id}/view` (khi mở chi tiết hoặc xem thực sự). Sử dụng Redis `SET NX EX 300` (hoặc fallback cửa sổ 5 phút trong `watch_events`) để **không tăng `views_count` khi F5 liên tục**.
  - *Engagement*: Like, Comment, Share, Bookmark làm cập nhật `engagement_score`.
- **Share**: `POST /api/v1/posts/{post_id}/share` kiểm tra visibility, ghi `post_shares` với chống trùng trong 10 phút và phát sự kiện `post.shared`; `GET /api/v1/posts/{post_id}/share-link` trả link chia sẻ công khai khi hợp lệ.

## 4. Hashtags
- `GET /api/v1/hashtags/trending`, `GET /api/v1/hashtags/search?q=`, `GET /api/v1/hashtags/{tag}/posts?sort=top|recent&limit=&offset=`.
- Chuẩn hóa không phân biệt hoa/thường (`tag_normalized`), không đếm bài viết `DRAFT`, `PRIVATE` hoặc `DELETED` vào xu hướng công khai.
