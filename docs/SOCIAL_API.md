# VYRO SOCIAL — SOCIAL FEED API SPECIFICATION

Mọi response sử dụng Envelope chuẩn `ApiResponse`:
```json
{
  "success": true,
  "data": { ... },
  "error": null,
  "meta": { "request_id": "...", "next_cursor": "...", "has_more": true }
}
```

## 1. Feed Endpoints
| Method | Endpoint | Auth | Mô tả |
| --- | --- | --- | --- |
| `GET` | `/api/v1/feed/for-you?cursor=&limit=&post_type=` | Optional | Bảng tin For You MVP ranking + cursor |
| `GET` | `/api/v1/feed/following?cursor=&limit=` | Required | Bài viết mới nhất từ người đang theo dõi |
| `POST` | `/api/v1/feed/watch-events` | Optional | Ghi batch sự kiện xem video |

## 2. Post Management
| Method | Endpoint | Auth | Mô tả |
| --- | --- | --- | --- |
| `POST` | `/api/v1/posts` | Required | Tạo bài `TEXT`/`IMAGE`/`VIDEO`/`MIXED` (`PUBLISHED`/`DRAFT`) |
| `GET` | `/api/v1/posts/{post_id}` | Optional | Chi tiết bài viết (check visibility/block/private) |
| `PATCH` | `/api/v1/posts/{post_id}` | Owner | Cập nhật nội dung, visibility, media, xuất bản draft |
| `DELETE` | `/api/v1/posts/{post_id}` | Owner / Mod | Soft delete bài viết & cập nhật counters |
| `GET` | `/api/v1/users/me/drafts` | Required | Danh sách bản nháp của tôi |

## 3. Interactions & Discovery
| Method | Endpoint | Auth | Mô tả |
| --- | --- | --- | --- |
| `POST` / `DELETE` | `/api/v1/posts/{post_id}/like` | Required | Thích / bỏ thích bài viết |
| `GET` | `/api/v1/posts/{post_id}/likes` | Optional | Danh sách người đã thích (phân trang) |
| `POST` / `DELETE` | `/api/v1/posts/{post_id}/bookmark` | Required | Lưu / bỏ lưu bài viết |
| `GET` | `/api/v1/users/me/bookmarks` | Required | Danh sách bài viết đã lưu của riêng mình |
| `POST` | `/api/v1/posts/{post_id}/view` | Optional | Ghi nhận lượt xem thực tế (chống spam F5) |
| `POST` | `/api/v1/posts/{post_id}/share` | Optional | Ghi nhận chia sẻ (anti-spam + `post.shared`) |
| `GET` | `/api/v1/posts/{post_id}/share-link` | Optional | Lấy URL chia sẻ bài viết hợp lệ |
| `GET` / `POST` | `/api/v1/posts/{post_id}/comments` | Opt/Req | Xem / tạo bình luận & reply |
| `PATCH` / `DELETE` | `/api/v1/comments/{comment_id}` | Owner | Sửa / xóa bình luận |
| `GET` | `/api/v1/comments/{comment_id}/replies` | Optional | Lấy danh sách phản hồi |
| `POST` / `DELETE` | `/api/v1/comments/{comment_id}/like` | Required | Thích / bỏ thích bình luận |
| `POST` | `/api/v1/comments/{comment_id}/pin` | Post Owner | Ghim bình luận gốc |
| `GET` | `/api/v1/hashtags/trending` | Public | Hashtag thịnh hành |
| `GET` | `/api/v1/hashtags/search?q=` | Public | Tìm hashtag (case-insensitive) |
| `GET` | `/api/v1/hashtags/{tag}/posts` | Optional | Danh sách bài công khai theo hashtag |

## 4. Follow & Social Graph
| Method | Endpoint | Auth | Mô tả |
| --- | --- | --- | --- |
| `POST` / `DELETE` | `/api/v1/users/{user_id}/follow` | Required | Theo dõi / hủy theo dõi |
| `GET` | `/api/v1/users/{user_id}/followers` | Optional | Danh sách người theo dõi |
| `GET` | `/api/v1/users/{user_id}/following` | Optional | Danh sách đang theo dõi |
| `GET` | `/api/v1/users/{user_id}/follow-status` | Required | Trạng thái follow hai chiều |
| `GET` | `/api/v1/users/suggestions` | Optional | Gợi ý tài khoản thực từ DB |
