# PROMPT 15 — VYRO Analytics & Creator Dashboard Implementation Report

> Báo cáo triển khai thực tế phân hệ **VYRO Analytics & Creator Dashboard** (Prompt 15) trên repository `vyro-social`.

---

## 1. Tóm tắt kiến trúc & tệp đã tạo / cập nhật

### A. Database Schema & Migrations (`apps/api`)
- **`apps/api/src/modules/analytics/models.py`**:
  - `AnalyticsEvent`: lưu event thô đã whitelist metadata, `dedup_key`, `is_valid_view`, `watch_duration_ms`, `video_duration_ms`, `completion_rate`, `surface`, `occurred_at`.
  - `AnalyticsIngestionError`: nhật ký lỗi validation / blocked metadata khi ingest event.
  - `CreatorHourlyStat`, `ContentDailyStat`, `PlatformDailyStat`: bảng tổng hợp theo giờ/ngày cho Creator, Content và Platform.
  - `AnalyticsAggregationJob`: sổ theo dõi trạng thái job (`RUNNING`, `COMPLETED`, `RETRY_SCHEDULED`, `FAILED`), số lần thử và lịch retry backoff.
  - `AnalyticsExportJob`: quản lý yêu cầu xuất CSV, đường dẫn object lưu trữ private và thời hạn chữ ký.
- **`apps/api/src/modules/creator_economy/models.py`**: mở rộng `CreatorDailyStat` thêm 11 cột (`impressions_count`, `unique_viewers`, `rewatches_count`, `avg_watch_duration_ms`, `completion_rate`, `saves_count`, `followers_lost`, `net_follower_growth`, `profile_visits`, `published_count`, `returning_viewers`).
- **`apps/api/alembic/versions/0018_phase14_analytics.py`** & **`apps/api/alembic/env.py`**: migration đồng bộ PostgreSQL và SQLite (`upgrade` và `downgrade` đều đã chạy kiểm thử).

### B. Analytics Backend Services, Privacy & Workers
- **`apps/api/src/modules/analytics/ingestion.py`**: `AnalyticsIngestionService` kiểm tra batch events, chặn metadata nhạy cảm (`SENSITIVE_METADATA_REJECTED`), whitelist metadata, kiểm tra tỷ lệ hợp lệ view (`>= 3000ms` hoặc `completion_rate >= 0.1` cho video/mixed; `>= 1500ms` hoặc `metadata.tab == "detail"` cho ảnh/văn bản), tách dedup 5 phút giữa sub-threshold bounce vs valid view, và rate limit (`120/60s`).
- **`apps/api/src/modules/analytics/aggregation.py`**: `AnalyticsAggregationService` tổng hợp idempotent theo daily/hourly/content/platform và timezone offset (`-720..+840` phút), tự động invalidate cache theo prefix và ghi nhận backoff `RETRY_SCHEDULED` -> `FAILED` khi có lỗi.
- **`apps/api/src/modules/analytics/service.py`**: `CreatorAnalyticsQueryService` (overview, timeseries `hourly`/`daily`/`weekly`/`monthly`, content ranking & detail kèm retention milestones, audience insights không thu thập/suy đoán PII) & `AdminAnalyticsService` (DAU/WAU/MAU, sản lượng, lỗi ingestion, job queue).
- **`apps/api/src/modules/analytics/export_service.py`**: `AnalyticsExportService` tạo CSV `utf-8-sig` không PII người xem, cấp URL tải có HMAC hết hạn 1 giờ và chặn IDOR `403`.
- **`apps/api/src/modules/analytics/cache.py`**: `AnalyticsCache` Redis TTL + fallback in-memory.
- **`apps/api/src/modules/analytics/router.py`** & **`apps/api/src/main.py`**: gắn 3 routers (`/analytics/events`, `/creator/analytics/*`, `/admin/analytics/*`).
- **`apps/api/src/modules/creator_economy/router.py`**: nâng cấp `/creator/analytics/overview` & `/creator/analytics/rollup` giữ tương thích ngược Prompt 01–14.
- **`apps/api/src/modules/social_feed/service.py`**, **`users_auth/service.py`**, **`workers/arq_worker.py`**, **`privacy_security/data_lifecycle.py`**:
  - Phát event nội bộ cho `CONTENT_PUBLISHED`, `CONTENT_DELETED`, `FOLLOW`, `UNFOLLOW`, `PROFILE_VISIT`.
  - Đăng ký ARQ background jobs `run_analytics_aggregation_job` & `run_platform_analytics_job`.
  - Bổ sung chính sách `analytics_raw_events` (90 ngày), dọn CSV hết hạn ở `run_retention_cleanup()` và ẩn danh `AnalyticsEvent` / đánh dấu `DELETED` với `AnalyticsExportJob` khi xóa tài khoản.

### C. Frontend Creator Dashboard & Admin Platform Analytics (`apps/web`)
- **`apps/web/src/lib/analytics-api.ts`**: API client typed + formatters (`getClientTzOffsetMinutes`, `formatWatchDuration`, `formatPctRatio`).
- **`apps/web/src/components/creator/`**: `CreatorNav.tsx`, `DateRangeBar.tsx`, `AnalyticsCharts.tsx` (`MetricKpiCard`, `AccessibleTrendChart`, `HorizontalComparisonChart`).
- **Creator Routes**: `/creator` (`CreatorNav` + nút chuyển nhanh `/creator/dashboard`), `/creator/dashboard`, `/creator/analytics`, `/creator/content` (bảng + chi tiết nội dung), `/creator/audience`.
- **Admin Route**: Tab **Platform Analytics** trong `/admin` (`src/app/admin/page.tsx`).

### D. Tài liệu & Kiểm thử
- Kiến trúc & vận hành: [`docs/ANALYTICS_ARCHITECTURE.md`](../docs/ANALYTICS_ARCHITECTURE.md)
- Backend tests: [`apps/api/tests/test_prompt15_analytics.py`](../apps/api/tests/test_prompt15_analytics.py) (`7/7` pass)
- Frontend tests: [`apps/web/tests/analytics.test.mjs`](../apps/web/tests/analytics.test.mjs) (`3/3` pass)

---

## 2. Kết quả kiểm chứng (Đã chạy thực tế sau chỉnh sửa cuối)

| Hạng mục | Lệnh chạy | Kết quả |
| :--- | :--- | :--- |
| **Backend Code Style** | `.\.venv\Scripts\python.exe -m ruff check src tests` & `ruff format --check src tests` | **0 lỗi**, 161 tệp chuẩn format |
| **Backend Static Typing** | `.\.venv\Scripts\python.exe -m mypy src` | **0 lỗi** trên 141 source files |
| **Backend Full & Analytics Suites** | `pytest -v` (`76/76` Prompt 00–15) & re-run `test_prompt15_analytics.py` + `test_phase5_creator.py` (`10/10`) | **76 passed, 0 failed** (Prompt 00–15); **10 passed, 0 failed** ở lần chạy lại sau cùng |
| **Database Migration** | `.\.venv\Scripts\python.exe -m alembic upgrade head` (`sqlite+aiosqlite:///./vyro_local.db`) | Thành công (`0017_phase13_privacy_security -> 0018_phase14_analytics`) |
| **Frontend Typecheck & Lint** | `npm run typecheck` & `npm run lint` | **0 errors, 0 ESLint warnings** (`✔ No ESLint warnings or errors`) |
| **Frontend Unit/Integration Tests** | `node --test tests\*.test.mjs` | **45 passed, 0 failed** (bao gồm `3/3` trong `analytics.test.mjs`) |
| **Frontend Production Build** | `npm run build` (`next build`) | **Thành công** — `49/49` routes |
| **Live Browser E2E (`http://127.0.0.1:3000`)** | Browser subagent (Desktop `1440x900` + Mobile `390x844`) | Đăng ký/OTP -> tạo bài -> `/creator`, `/creator/dashboard` (lọc ngày, CSV export `READY`), `/creator/analytics` (4 mức granularity), `/creator/content` (chi tiết bài), `/creator/audience`; kiểm tra lại mobile `390x844` không tràn ngang (`html`/`main` `375.2px`, `maxChildRight=359.2px`), **0 console errors, 0 page errors, 0 HTTP >= 500** |
