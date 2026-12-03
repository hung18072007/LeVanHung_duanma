# PROMPT 12 AUDIT — VYRO TRUST & SAFETY, CONTENT MODERATION & COMMUNITY PROTECTION

**Ngày audit:** 2026-12-02  
**Branch:** `main` (commit `b18290e`)  
**Phương pháp:** Đối chiếu trực tiếp source code `apps/api/src`, `apps/web/src`, Alembic migrations (`0001`–`0014`) và kết quả collect 54 test backend (`pytest --collect-only`). Không coi mock UI hoặc DB model chưa nối route là đã hoàn thành.

---

## 1. Bảng kiểm tra hiện trạng (Prompt 01–11)

| Chức năng | Đã có | Đang làm | Chưa có | Cần sửa |
|---|---|---|---|---|
| **Authentication & Session Security** | JWT RS256/HS256, refresh rotation + reuse detection, lockout khi đăng nhập sai, `auth_sessions`, RBAC `USER/CREATOR/MODERATOR/ADMIN/SUPER_ADMIN` (`users_auth/dependencies.py`) | — | — | Kiểm tra kiểm soát suspension expiration tự động & đồng bộ enforcement status |
| **Audit Logs (`audit_logs`)** | Bảng `audit_logs` trong `core_shared/models.py`, `_write_audit` trong `admin_panel/router.py` và `users_auth/service.py` | — | Bảng `moderation_audit_logs` chuyên biệt bất biến (append-only enforcement/moderation audit) và filter tìm kiếm chi tiết trên UI moderation | Cấm sửa/xóa `moderation_audit_logs` từ moderator API |
| **Block User (`user_blocks`)** | Model `UserBlock`, `POST/DELETE /users/{id}/block`, `GET /users/me/blocked`, `UsersFacade.get_blocked_user_ids` / `is_blocked_pair`, lọc trong `social_feed`, `messaging`, `recommendations`, mention | — | Giao diện cài đặt quản lý danh sách đã chặn đầy đủ, trạng thái quan hệ an toàn hợp nhất | Đồng bộ `get_suggested_users` & mention/tương tác khi có block |
| **Mute User** | Mới có mute từng *hội thoại* (`conversation_members.muted_until`) | — | Bảng `user_mutes`, API `POST/DELETE /users/{id}/mute`, `GET /users/me/muted`, lọc feed/thông báo theo người dùng bị mute, UI quản lý | Tích hợp vào `social_feed`, `recommendations`, `notifications` mà không thông báo cho người bị mute |
| **Restrict User** | — | — | Bảng `user_restrictions`, API `POST/DELETE /users/{id}/restrict`, `GET /users/me/restricted`, kiểm soát hiển thị comment & hạn chế tương tác/DM, UI quản lý | Phân biệt rõ với Block và Mute |
| **Reporting System** | Bảng `content_reports` (`admin_panel/models.py`), endpoint sơ khai `POST /users/{id}/report`, `POST /posts/{id}/report`, `POST /messages/{id}/report` | — | Hệ thống `reports` & `report_evidence` chuẩn Prompt 12, `POST /reports`, `GET /reports/me`, `POST /comments/{id}/report`, report `IMAGE`/`VIDEO`/`CONVERSATION`/`PROFILE`, phát hiện trùng lặp, priority, assignment, internal notes, evidence snapshot có ACL | Bảo vệ danh tính người báo cáo & tương thích ngược với `ContentReport` hiện có |
| **Content Moderation Engine** | Trường `posts.moderation_status`, endpoint `DELETE /admin/posts/{id}` | — | Bảng `moderation_tasks`, `moderation_results`, `moderation_policies`, `moderation_actions`, pipeline `CONTENT_CREATED -> VALIDATION -> RULE_CHECK -> AI_ANALYSIS -> RISK_SCORING -> MODERATION_DECISION`, scoring `LOW/MEDIUM/HIGH/CRITICAL` | Tích hợp tự động vào post/comment/profile/media mà không auto-ban bằng AI |
| **AI Content Safety (`ModerationProvider`)** | `LLMGateway`, `PROVIDER_ADAPTERS` (`vyro_local`, Gemini, OpenAI, Anthropic, Ollama), `ai_studio/guardrails.py` (`scrub_pii`, `detect_prompt_injection`) | — | Interface `ModerationProvider` (`analyze_text/image/video/audio/profile/comment`), timeout/retry/rate limit/quota/fallback trung thực, tracking `model_version` & `policy_version`, AI moderation metrics | Không dùng AI làm cơ chế duy nhất; khi provider không sẵn sàng phải fallback rule-based + flag `NEEDS_REVIEW` thay vì báo đã duyệt |
| **Anti-Spam & Abuse Prevention** | `core_shared/rate_limit.py` (Sliding Window Redis/memory fallback) ở login, follow, like, comment, share, message | — | Bảng `spam_events`, phát hiện hành vi hàng loạt (follow/unfollow/like/comment/DM burst, duplicate content, hashtag/link spam, interaction manipulation), risk signals & cooldown/challenge | Không khóa vĩnh viễn dựa trên 1 tín hiệu đơn lẻ |
| **Copyright Management** | — | — | Bảng `copyright_complaints`, API `POST /copyright/complaints`, `GET /copyright/complaints/me`, `GET/POST /admin/copyright/complaints...`, UI gửi & xử lý khiếu nại bản quyền | Không tự động xóa nội dung từ 1 báo cáo chưa xác minh |
| **User Violations & Enforcement** | `users.status` (`ACTIVE/SUSPENDED/BANNED`), `users.suspended_until`, `PATCH /admin/users/{id}/status` | — | Bảng `user_violations`, `user_suspensions`, các mức `WARNING`, `VISIBILITY_RESTRICTION`, `CONTENT_REMOVAL`, `COMMENT_RESTRICTION`, `MESSAGING_RESTRICTION`, `TEMPORARY_SUSPENSION`, `PERMANENT_SUSPENSION`, tự động hết hạn suspension, API `/users/me/violations` & `/admin/users/{id}/restrictions|suspensions` | Chặn `MODERATOR` tự ban vĩnh viễn hoặc AI tự ban |
| **Appeal System** | — | — | Bảng `appeals`, `appeal_reviews`, API `POST /appeals`, `GET /appeals/me`, `GET /admin/appeals`, `POST /admin/appeals/{id}/decision`, tách người review độc lập với moderator ra quyết định ban đầu | Không cho user tự tạo quyết định hoặc moderator tự duyệt khiếu nại quyết định của mình |
| **Moderator & Admin Dashboard UI** | `/admin` có tab cơ bản xem `content_reports` (OPEN -> DISMISSED/REMOVE_TARGET) & `audit_logs` | — | Trang chuyên biệt `/admin/moderation` (Overview metrics, Moderation Queue với filter/search/priority/assignment/evidence/notes, User Safety history/enforcement, Appeals queue, Copyright queue, Anti-spam events, AI Moderation Analytics) | Tôn trọng phân quyền `MODERATOR` vs `ADMIN` vs `SUPER_ADMIN` |
| **User Safety & Guidelines UX** | Nút Block/Report tối giản trong `ProfileView.tsx` & `PostCard.tsx` (`window.alert`/hardcode lý do) | — | Report Modal đầy đủ (nhiều lý do & mô tả), Block/Mute/Restrict confirmation & settings (`/settings/safety`), Account Status & Violation Details + Appeal Form (`/safety/account-status`), Community Guidelines (`/guidelines`) | Thay toàn bộ thao tác cứng bằng flow chuẩn kết nối API thật |

---

## 2. Kết luận kiến trúc triển khai Prompt 12
1. **Giữ nguyên toàn bộ API/DB/Test từ Prompt 01–11:**
   - Tiếp tục sử dụng `user_blocks`, `audit_logs`, `content_reports`, `core_shared/rate_limit.py`, `modules/ai_studio/providers.py`, `modules/notifications/service.py`.
   - Mở rộng thêm module chuyên biệt `apps/api/src/modules/trust_safety/` và Alembic migration `0015_phase11_trust_safety.py`.
   - Đồng bộ dữ liệu từ các endpoint báo cáo hiện có (`/users/{id}/report`, `/posts/{id}/report`, `/messages/{id}/report`, `/admin/reports`) với hệ thống Trust & Safety mới để không làm gãy bài test Prompt 01–11 nào.
2. **Bảo mật & Nguyên tắc cốt lõi:**
   - Ẩn hoàn toàn danh tính người báo cáo (`reporter_id`) và nội dung `internal_notes` khỏi người bị báo cáo và người dùng thường.
   - Evidence snapshot thuộc quyền kiểm soát `PRIVATE` / signed URL có thời hạn (`HMAC-SHA256` token ngắn hạn), chỉ `MODERATOR`/`ADMIN`/`SUPER_ADMIN` hợp lệ được đọc.
   - `moderation_audit_logs` là append-only; không cung cấp API sửa/xóa cho bất kỳ vai trò nào.
   - Tách biệt moderator xử lý vi phạm ban đầu và moderator/admin xét duyệt `appeal_reviews`.
