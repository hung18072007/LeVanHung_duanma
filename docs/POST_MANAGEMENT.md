# VYRO SOCIAL — POST MANAGEMENT & MEDIA PIPELINE INTEGRATION

## 1. Các loại bài viết & Trạng thái
- **`post_type`**:
  - `TEXT`: Bắt buộc có `caption` không rỗng, không đính kèm `media_items`.
  - `IMAGE`: Yêu cầu 1 đến `media.image.max_per_post` (mặc định 10) ảnh thuộc sở hữu tác giả và đang ở trạng thái `READY`.
  - `VIDEO`: Yêu cầu đúng 1 tệp video thuộc sở hữu tác giả ở trạng thái `READY`.
  - `MIXED`: Kết hợp ảnh + video hoặc text (tối đa 10 media), không cho phép rỗng cả nội dung lẫn media.
- **`visibility`**: `PUBLIC`, `FOLLOWERS`, `PRIVATE`.
- **`status`**: `DRAFT` (chỉ tác giả thấy tại `/users/me/drafts`), `PUBLISHED`, `HIDDEN`, `DELETED` (soft delete).

## 2. Lifecycle & Quyền sở hữu
- `POST /api/v1/posts`: Kiểm tra quyền sở hữu & trạng thái `READY` của từng `media_id` qua `MediaFacade.require_owned_ready_media`, không tin MIME client gửi lên.
- `GET /api/v1/posts/{post_id}`: Tôn trọng `PRIVATE`, `FOLLOWERS`, `is_private_account`, `UserBlock` và `DRAFT`.
- `PATCH /api/v1/posts/{post_id}`: Chỉ `post.author_id` mới được chỉnh sửa `caption`, `visibility`, `allow_comments`, `status`, `hashtags`, `media_items`. Tự động đồng bộ lại số lượng bài viết công khai và số bài viết của từng hashtag.
- `DELETE /api/v1/posts/{post_id}`: Chỉ tác giả hoặc `MODERATOR`/`ADMIN` (`moderation:delete_content`). Thực hiện soft delete (`deleted_at`, `status="DELETED"`), giảm counter an toàn không âm và gỡ khỏi hashtag trends.

## 3. Chạy Migration & Test
```powershell
cd apps\api
$env:PYTHONPATH = "src"
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\pytest.exe tests\test_prompt05_social.py -v
```
