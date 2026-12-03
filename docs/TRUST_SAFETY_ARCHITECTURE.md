# VYRO TRUST & SAFETY ARCHITECTURE

**Phiên bản:** Prompt 12 (`0015_phase11_trust_safety`)  
**Phạm vi:** Bảo vệ người dùng, nhà sáng tạo, người nhắn tin, kiểm duyệt viên và cộng đồng VYRO.

---

## 1. Kiến trúc tổng thể (Modular Monolith)

Module `apps/api/src/modules/trust_safety/` tích hợp chặt với các module cốt lõi từ Prompt 01–11 mà không tạo hệ thống tách rời hoặc phá vỡ API cũ:

```
users_auth (UserBlock, UserFollow, User, RBAC)
     │
     ▼
trust_safety
 ├── models.py (user_mutes, user_restrictions, reports, report_evidence,
 │              moderation_policies, moderation_tasks, moderation_results,
 │              moderation_actions, user_violations, user_suspensions,
 │              appeals, appeal_reviews, copyright_complaints,
 │              spam_events, moderation_audit_logs)
 ├── policies.py (Chính sách mặc định, HMAC signed evidence URLs, auto-expiration)
 ├── ai_moderation.py (ModerationProvider kế thừa ai_studio/providers.py)
 ├── anti_spam.py (Sliding window + multi-signal behavioral spam scoring)
 ├── enforcement.py (Xử lý & khôi phục nội dung/tài khoản có audit log)
 ├── service.py (Điều phối toàn bộ workflow)
 └── router.py (REST APIs người dùng, kiểm duyệt viên & quản trị viên)
```

## 2. Phân biệt Block vs Mute vs Restrict

| Thuộc tính | Block (`user_blocks`) | Mute (`user_mutes`) | Restrict (`user_restrictions`) |
|---|---|---|---|
| Xem hồ sơ / bài viết công khai | Bị chặn (403) | Vẫn xem được | Vẫn xem được |
| Theo dõi hai chiều | Tự động hủy follow, cấm follow mới | Giữ nguyên | Giữ nguyên |
| Hiển thị trên Feed | Ẩn hoàn toàn | Ẩn theo `mute_posts` | Không ảnh hưởng feed |
| Tin nhắn trực tiếp | Chặn hoàn toàn | Tùy `mute_notifications` | Chặn / hạn chế DM mới theo `restrict_messages` |
| Bình luận vào bài viết | Bị chặn | Bình thường | Đánh dấu `PENDING_APPROVAL` — chỉ chủ bài viết & người bị restrict thấy |
| Thông báo cho đối phương | Không | Không | Không |

## 3. Tích hợp liên module

- **Social Feed (`social_feed`):** Lọc tác giả bị block và mute khỏi `/feed/for-you` và `/feed/following`; kiểm tra `COMMENT_RESTRICTION` khi đăng bình luận; ẩn bình luận từ tài khoản bị restrict; chạy sàng lọc `screen_user_content()` khi đăng bài/bình luận.
- **Messaging (`messaging`):** Kiểm tra `MESSAGING_RESTRICTION` khi gửi tin nhắn; chặn DM khi có quan hệ `UserBlock` hoặc `UserRestriction` (`restrict_messages=True`).
- **Notifications (`notifications`):** Bỏ qua thông báo xuất phát từ tài khoản bị mute (`mute_notifications`) hoặc bị restrict (`restrict_interactions`); phát sự kiện hệ thống `trust_safety.*` mà không rò rỉ danh tính người báo cáo.
- **RBAC (`users_auth/dependencies.py`):** Tự động khôi phục tài khoản `SUSPENDED` khi `suspended_until <= now`; chặn `MODERATOR` tự áp dụng/gỡ `PERMANENT_SUSPENSION`.
