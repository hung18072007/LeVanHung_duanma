# PROMPT 12 IMPLEMENTATION REPORT — VYRO TRUST & SAFETY, CONTENT MODERATION & COMMUNITY PROTECTION SYSTEM

**Ngày hoàn thành:** 2026-12-03  
**Branch:** `main` (chưa tự động commit/push theo quy tắc dự án)  
**Trạng thái:** **Hoàn thiện lõi Trust & Safety và xác minh end-to-end (Backend + Frontend + Live Chromium E2E)**; còn giới hạn bởi môi trường dev Windows cục bộ (chưa bật Redis service, external AI moderation keys, ClamAV/FFmpeg và chưa có Livestream module nên đối tượng `LIVESTREAM` mới ở mức schema hỗ trợ sẵn).

---

## 1. Kết quả Audit
Chi tiết đối chiếu source code, migrations và test trước khi triển khai được ghi tại `docs/PROMPT_12_AUDIT.md`.

## 2. Chức năng đã tồn tại trước đó (từ Prompt 01–11)
- Authentication JWT + Refresh rotation, RBAC (`USER`, `CREATOR`, `MODERATOR`, `ADMIN`, `SUPER_ADMIN`).
- `user_blocks` + `/users/{id}/block` + `/users/me/blocked` + lọc block trong `social_feed`, `messaging`, `recommendations`, mention.
- `content_reports`, `/admin/reports`, `/admin/reports/{id}/resolve`, `audit_logs`, `core_shared/rate_limit.py`, `ai_studio/providers.py`, `notifications/service.py`.

## 3. Chức năng mới triển khai (Prompt 12)
1. **User Safety (Block, Mute, Restrict):** `user_mutes`, `user_restrictions`, API `/users/{id}/mute`, `/users/{id}/restrict`, `/users/{id}/safety-status`, `/users/me/muted`, `/users/me/restricted`, lọc feed theo mute, ẩn comment của người bị restrict dưới dạng `PENDING_APPROVAL`, chặn DM từ người bị restrict và không gửi thông báo cho đối phương.
2. **Reporting System & Evidence ACL:** Bảng `reports` và `report_evidence`, hỗ trợ 9 loại đối tượng và 16 danh mục, phát hiện trùng lặp, phân loại ưu tiên (`CRITICAL`/`HIGH`/`MEDIUM`), tạo `ModerationTask`, đồng bộ `ContentReport`, ký URL bằng chứng HMAC-SHA256 kèm kiểm soát role.
3. **Content Moderation & AI Content Safety (`ModerationProvider`):** `HybridModerationService` tái sử dụng `ai_studio/providers.py` + `ai_studio/guardrails.py`, phân biệt ngữ cảnh giáo dục/tin tức, có timeout, retry, quota/rate-limit, fallback trung thực (không giả AI, không auto-ban bằng AI).
4. **Anti-Spam Đa tín hiệu:** `AntiSpamService` ghi nhận `SpamEvent` cho `HASHTAG_SPAM`, `LINK_SPAM`, `DUPLICATE_CONTENT` và velocity events; thang phản ứng lũy tiến, không khóa oan từ 1 tín hiệu đơn lẻ.
5. **Copyright Complaints:** Tiếp nhận khiếu nại bản quyền, lưu `decision_history_json`, không tự động xóa từ 1 báo cáo chưa xác minh, hỗ trợ `TAKEN_DOWN` và `RESTORED`.
6. **Violations, Enforcement & Expiration:** Đầy đủ 7 mức xử lý (`WARNING`, `VISIBILITY_RESTRICTION`, `CONTENT_REMOVAL`, `COMMENT_RESTRICTION`, `MESSAGING_RESTRICTION`, `TEMPORARY_SUSPENSION`, `PERMANENT_SUSPENSION`), chặn `COMMENT_RESTRICTION` / `MESSAGING_RESTRICTION` tại runtime và tự động khôi phục khi hết hạn `ends_at`.
7. **Appeal System & Independent Review:** Gửi khiếu nại (`/appeals`), xét duyệt độc lập (người ra quyết định gốc bị chặn `403 INDEPENDENT_REVIEWER_REQUIRED`), tự động khôi phục nội dung & tài khoản khi `APPROVED`.
8. **Notifications & Frontend UI:** Tích hợp 8 sự kiện `trust_safety.*` (không rò rỉ danh tính người báo cáo), UI `/admin/moderation`, `/settings/safety`, `/safety/account-status`, `/guidelines`, `ReportModal`, `BlockConfirmModal`, `MuteSettingsModal`, `RestrictSettingsModal`.

## 4. Tệp đã tạo mới & chỉnh sửa
- **Migration & Models:** `apps/api/alembic/versions/0015_phase11_trust_safety.py`, `apps/api/alembic/env.py`, `apps/api/src/modules/trust_safety/models.py`, `apps/api/src/modules/social_feed/models.py`.
- **Backend Trust & Safety:** `apps/api/src/modules/trust_safety/{__init__,schemas,policies,ai_moderation,anti_spam,enforcement,service,router}.py`.
- **Backend Integration:** `apps/api/src/main.py`, `apps/api/src/modules/users_auth/{dependencies,facade,schemas,service,router}.py`, `apps/api/src/modules/social_feed/{schemas,service,router}.py`, `apps/api/src/modules/messaging/{schemas,service,router}.py`, `apps/api/src/modules/notifications/{service,handlers}.py`.
- **Frontend:** `apps/web/src/lib/trust-safety-api.ts`, `apps/web/src/lib/api-client.ts`, `apps/web/src/components/safety/{ReportModal,UserSafetyControls}.tsx`, `apps/web/src/components/profile/ProfileView.tsx`, `apps/web/src/components/feed/PostCard.tsx`, `apps/web/src/components/settings/SettingsNav.tsx`, `apps/web/src/app/settings/safety/page.tsx`, `apps/web/src/app/safety/account-status/page.tsx`, `apps/web/src/app/guidelines/page.tsx`, `apps/web/src/app/admin/page.tsx`, `apps/web/src/app/admin/moderation/page.tsx`.
- **Tests & Docs:** `apps/api/tests/test_prompt12_trust_safety.py`, `apps/web/tests/trust-safety.test.mjs`, và 8 tài liệu trong `docs/`.

## 5. Database Migrations
- Revision mới: `0015_phase11_trust_safety` (nâng từ `0014_phase10_messaging_notifications`), thêm 15 bảng (`user_mutes`, `user_restrictions`, `reports`, `report_evidence`, `moderation_policies`, `moderation_tasks`, `moderation_results`, `moderation_actions`, `user_violations`, `user_suspensions`, `appeals`, `appeal_reviews`, `copyright_complaints`, `spam_events`, `moderation_audit_logs`) và cột `comments.moderation_status`.

## 6. API Endpoints chính (prefix `/api/v1`)
- **User Safety:** `POST/DELETE /users/{user_id}/mute`, `GET /users/me/muted`, `POST/DELETE /users/{user_id}/restrict`, `GET /users/me/restricted`, `GET /users/{user_id}/safety-status`, `GET /users/me/violations`, `GET /users/me/account-safety-status`, giữ nguyên `/users/{id}/block`, `/users/me/blocked`.
- **Reports & Policies:** `GET /safety/policies`, `POST /reports`, `GET /reports/me`, `POST /comments/{comment_id}/report`, `POST /posts/{post_id}/report`, `POST /users/{user_id}/report`, `POST /messages/{message_id}/report`.
- **Moderation & Evidence (Moderator/Admin):** `GET /admin/moderation/overview`, `GET /admin/moderation/reports`, `GET /admin/reports/{report_id}`, `PATCH /admin/reports/{report_id}/assign`, `POST /admin/reports/{report_id}/notes`, `POST /admin/reports/{report_id}/decision`, `GET /moderation/evidence/{evidence_id}?expires=...&token=...`, `GET /admin/moderation/queue`, `POST /admin/moderation/analyze`, `POST /admin/moderation/{task_id}/review`, `POST /admin/moderation/{task_id}/action`, `GET /admin/moderation/spam-events`, `GET /admin/moderation/audit-logs`.
- **Enforcement, Appeals & Copyright:** `GET /admin/users/{user_id}/violations`, `POST /admin/users/{user_id}/restrictions`, `POST /admin/users/{user_id}/suspensions`, `POST /admin/users/{user_id}/suspensions/lift`, `POST /appeals`, `GET /appeals/me`, `GET /admin/appeals`, `POST /admin/appeals/{appeal_id}/decision`, `POST /copyright/complaints`, `GET /copyright/complaints/me`, `GET /admin/copyright/complaints`, `POST /admin/copyright/complaints/{complaint_id}/decision`.

## 7. Frontend Routes & Components
- `/guidelines` — Tiêu chuẩn cộng đồng.
- `/settings/safety` — Quản lý Blocked / Muted / Restricted accounts.
- `/safety/account-status` — Trạng thái tài khoản, chi tiết vi phạm, đơn khiếu nại, báo cáo đã gửi & bản quyền.
- `/admin/moderation` — Trust & Safety Moderation Studio.
- Modal tích hợp trên Profile & Feed: `ReportModal`, `BlockConfirmModal`, `MuteSettingsModal`, `RestrictSettingsModal`.

## 8. Security Controls
- RBAC chặt (`require_roles("MODERATOR", "ADMIN", "SUPER_ADMIN")`), cấm `MODERATOR` áp/gỡ khóa vĩnh viễn.
- Tách người xét duyệt appeal độc lập (`INDEPENDENT_REVIEWER_REQUIRED`).
- `moderation_audit_logs` bất biến (không có endpoint sửa/xóa).
- Private evidence ký HMAC-SHA256 có TTL + kiểm tra role moderator/admin.
- PII scrubbing trước khi gọi LLM ngoại; không rò rỉ danh tính người báo cáo hoặc `internal_notes`.

## 9. Kết quả Test & Build
- `ruff format --check src tests`: 132 files pass; `ruff check src tests`: `All checks passed!`.
- `mypy src`: `Success: no issues found in 115 source files`.
- `pytest -v`: **`58 passed`** (0 failed, 0 skipped — gồm 4 integration tests trong `tests/test_prompt12_trust_safety.py`).
- `test_alembic_upgrade_and_downgrade_sqlite`: **PASSED**.
- Frontend `node --test tests\*.test.mjs`: **`37 passed, 0 failed`**.
- `tsc --noEmit`: 0 lỗi; `next lint`: 0 cảnh báo/lỗi; `next build`: **`39/39` routes build thành công**.
- Browser Chromium E2E trên `http://127.0.0.1:3000`: Đã xác minh luồng Alice (`/guidelines`, `/u/...` Mute/Restrict/Report, `/settings/safety`, `/safety/account-status`) và Moderator (`/admin/moderation` nhận xử lý, xem Evidence JSON, gỡ nội dung, phân tích text, Audit Logs, responsive `390x844` và `1440x900`) với **0 lỗi Console** và **0 lỗi HTTP 4xx/5xx**.

## 10. Known Issues & Giới hạn môi trường
- Trên máy dev Windows chưa chạy Redis server, chưa cài FFmpeg/ClamAV, chưa cấu hình API key LLM ngoại (`GEMINI_API_KEY` / `OPENAI_API_KEY`) nên `HybridModerationService` fallback sang Rule Engine + đánh dấu `fallback_used = True` (không giả mạo kết quả AI).

## 11. Tính năng chưa hoàn thành đầy đủ (ngoài phạm vi hoặc phụ thuộc hạ tầng)
- Phân tích từng frame video/âm thanh sâu đòi hỏi worker FFmpeg + Whisper/Vision model ngoại.
- Tích hợp kiểm duyệt Livestream thời gian thực (module Livestream chưa tồn tại trong repo; schema `target_type="LIVESTREAM"` đã sẵn sàng).

## 12. Hướng dẫn chạy trên Windows (PowerShell)
```powershell
# Migrate DB
Set-Location "d:\Dữ Liệu C\Untitled\vyro-social\apps\api"
$env:DATABASE_URL = "sqlite+aiosqlite:///./vyro_local.db"
$env:PYTHONPATH = "src"
.\.venv\Scripts\alembic.exe upgrade head

# Chạy Backend & Frontend (2 cửa sổ PowerShell)
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000

Set-Location "d:\Dữ Liệu C\Untitled\vyro-social\apps\web"
npm run build
npm run start -- --hostname 127.0.0.1 --port 3000
```

## 13. Hướng dẫn kiểm thử bằng hai tài khoản
1. Tài khoản A đăng nhập, vào trang cá nhân tài khoản B (`/u/<bob>`) để thử **Mute**, **Restrict**, **Block** và **Report**. Kiểm tra lại tại `/settings/safety` và `/safety/account-status`.
2. Tài khoản Moderator/Admin đăng nhập, truy cập `/admin/moderation`, tiếp nhận báo cáo ở cột trái, kiểm tra snapshot bằng chứng, thực hiện `Gỡ nội dung` hoặc `Hạn chế bình luận`, và kiểm tra tab **Audit Logs**.
3. Tài khoản B vào `/safety/account-status` xem vi phạm, gửi **Khiếu nại**, sau đó dùng Moderator thứ 2 (khác người ra quyết định) vào tab **Khiếu nại** tại `/admin/moderation` để duyệt khôi phục.

## 14. Đánh giá mức độ sẵn sàng triển khai thực tế
- **Lõi ứng dụng (DB, API, RBAC, Enforcement, Appeals, Audit, UI):** Sẵn sàng cho môi trường Staging/Production nội bộ.
- **Trước khi mở public production quy mô lớn:** Cần bật Redis (distributed rate limit), cấu hình S3/MinIO + ClamAV + FFmpeg worker và khai báo external AI Safety key, cùng rà soát quy trình pháp lý DMCA thực tế cho module Bản quyền.
