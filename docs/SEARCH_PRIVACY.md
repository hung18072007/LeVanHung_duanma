# VYRO Search Privacy, Safety & Permission Filtering

Chính sách bảo mật và quyền riêng tư của hệ thống Search & Discovery được thực thi trực tiếp tại tầng truy vấn database trong `service.py`, `trending.py` và `explore_recs.py`.

## 1. Lọc Block, Mute & Restrict

- **Block 2 chiều**: Truy vấn `UsersFacade.get_blocked_user_ids(viewer_id)` loại bỏ toàn bộ user bị chặn hoặc đang chặn người xem khỏi:
  - Kết quả `/search` (users, posts, videos, images, comments).
  - Gợi ý `/search/suggestions`.
  - Bảng `/explore`, `/explore/trending`, `/explore/recommended`, `/explore/creators`.
- **Mute Author**: Truy vấn `get_muted_post_author_ids(viewer_id)` loại bỏ bài viết/comment của tác giả bị tắt tiếng khỏi kết quả tìm kiếm và khám phá của người xem.

## 2. Lọc Moderation & Visibility

- Mọi bài viết chỉ xuất hiện trong Search/Discovery khi thỏa đồng thời:
  - `Post.deleted_at IS NULL`
  - `Post.status == "PUBLISHED"`
  - `Post.moderation_status == "APPROVED"`
- Bài viết `visibility != "PUBLIC"` (hoặc `PRIVATE` / `DRAFT` / `HIDDEN` / `REJECTED`) **không bao giờ** rò rỉ ra tìm kiếm công khai, autocomplete hoặc trending.

## 3. Tài khoản riêng tư (`is_private_account`)

- Với tài khoản bật `is_private_account = True` mà người xem chưa follow (`ACCEPTED`) và không phải chủ tài khoản:
  - Các bài viết và bình luận của tài khoản này bị loại bỏ hoàn toàn khỏi `/search`, `/explore`, `/hashtags/{tag}/posts`.
  - Khi tìm trực tiếp user, hàm xếp hạng không so khớp trên `bio` và `full_name` (`include_private_fields=False`), đồng thời các trường nhạy cảm (`full_name`, `bio`, `followers_count`) được ẩn (`None`, `""`, `0`) để chỉ hiển thị định danh tối thiểu phục vụ gửi yêu cầu theo dõi.

## 4. Cô lập lịch sử tìm kiếm cá nhân

- Bảng `search_history` gắn chặt với `user_id`.
- Endpoint `GET / DELETE /api/v1/users/me/search-history*` yêu cầu JWT hợp lệ (`get_current_user`) và chỉ đọc/xóa bản ghi có `SearchHistory.user_id == current_user.id`.
- Autocomplete `recent_history` chỉ truy vấn lịch sử của chính `viewer_id`, tuyệt đối không trộn lịch sử giữa các tài khoản.
- Bảng phân tích quản trị `search_queries` chỉ lưu số đếm tổng hợp (`query_normalized`, `search_count`, `zero_result_count`, `click_count`) và không lưu bất kỳ PII (`user_id`, `email`, `ip_address`) nào.

## 5. Vô hiệu hóa Cache khi dữ liệu thay đổi (`search_cache.invalidate_prefixes`)

Khi phát sinh sự kiện xóa/cập nhật bài viết, cập nhật hồ sơ, chặn/bỏ chặn user hoặc xử lý kiểm duyệt (`approve/reject/hide`), hệ thống tự động gọi `search_cache.invalidate_prefixes("search:", "suggest:", "explore:", "trending:", "recs:", "hashtag:")` để ngăn dữ liệu nhạy cảm còn tồn đọng trong cache.
