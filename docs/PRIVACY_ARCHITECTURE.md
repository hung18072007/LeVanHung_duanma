# VYRO PRIVACY ARCHITECTURE (Prompt 14)

## 1. Tổng quan Kiến trúc Quyền riêng tư
Hệ thống quyền riêng tư của VYRO áp dụng nguyên tắc **Backend Enforcement First** — mọi kiểm tra quyền truy cập được thực thi ở tầng service/facade trước khi trả dữ liệu hoặc thực hiện hành động, không chỉ ẩn giao diện ở frontend.

- **Mô hình lưu trữ:** `user_privacy_settings` trong `apps/api/src/modules/users_auth/models.py` (cập nhật bởi migration `0017_phase13_privacy_security.py`).
- **Facade dùng chung:** `UsersFacade` (`apps/api/src/modules/users_auth/facade.py`) cung cấp bộ kiểm tra chuẩn hóa cho mọi module khác (`social_feed`, `messaging`, `discovery_search`, `notifications`, `ai_studio`, `recommendations`):
  - `_check_audience_rule`: ánh xạ thống nhất `EVERYONE`, `FOLLOWERS`, `FOLLOWING`, `MUTUAL`, `NOBODY`/`NO_ONE`.
  - `can_view_author_posts`, `can_comment_on_author`, `can_message_user`, `can_mention_user`, `can_tag_user`, `can_add_to_group`, `can_view_follow_list`, `get_non_discoverable_user_ids`.

## 2. Kiểm soát Riêng tư theo Phân lớp
1. **Account & Discovery Privacy (`/users/me/privacy` & `/settings/privacy`):**
   - `is_private_account`: yêu cầu duyệt yêu cầu theo dõi (`PENDING` -> `ACCEPTED` / `REJECT`).
   - `who_can_follow`: hỗ trợ tắt nhận theo dõi mới (`NOBODY`).
   - `allow_profile_discovery`: khi tắt (`False`), loại user khỏi `/search`, `/search/suggestions`, `/explore` creators, trending creators và `/users/suggestions`.
   - `show_followers_list`, `show_following_list`, `show_liked_posts`, `show_online_status`, `show_activity_status`.
2. **Interaction Privacy:**
   - `who_can_comment`, `who_can_message`, `who_can_mention`, `who_can_tag`, `who_can_add_to_group`.
   - `social_feed/service.py` kiểm tra `_validate_mentions` khi tạo bài viết & bình luận (`MENTION_NOT_ALLOWED` 403).
   - `messaging/service.py` kiểm tra `can_add_to_group` khi tạo nhóm hoặc thêm thành viên (`GROUP_ADD_RESTRICTED` 403).
3. **Content Visibility & Media:**
   - `default_post_visibility` (`PUBLIC`, `FOLLOWERS`, `PRIVATE`) tự động áp dụng khi client không ghi đè visibility.
   - EXIF/GPS stripping thực hiện bởi `apps/api/src/modules/media_pipeline/image_service.py` khi chuyển ảnh sang WebP.
   - Private media delivery URL được ký HMAC-SHA256 kèm thời hạn (`?expires=...&sig=...`).
4. **AI Privacy Controls:**
   - `allow_ai_memory` & `allow_personalized_feed`.
   - `GET /users/me/ai-privacy` & `DELETE /users/me/ai-data` cho phép xóa toàn bộ AI threads, messages, memory, vector profile và lịch sử tìm kiếm.

## 3. Nhật ký Kiểm toán Quyền riêng tư
Bảng `privacy_audit_logs` (`apps/api/src/modules/privacy_security/models.py`) ghi nhận các sự kiện riêng tư/dữ liệu ở chế độ append-only, loại trừ tuyệt đối token/mật khẩu/OTP plaintext.
