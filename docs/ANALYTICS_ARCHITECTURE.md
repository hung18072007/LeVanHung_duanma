# VYRO Analytics & Creator Dashboard — Architecture & Operations Guide

> Tài liệu mô tả kiến trúc, sự kiện, công thức chỉ số, pipeline tổng hợp, bảo mật & quyền riêng tư của phân hệ Analytics (Prompt 15) trong repository **VYRO Social Ecosystem**.

---

## 1. Kiến trúc tổng thể & Thành phần thực tế

Phân hệ Analytics mở rộng trực tiếp mô hình `CreatorDailyStat` hiện có của `creator_economy` và tích hợp chặt với `social_feed`, `users_auth`, `privacy_security`, `admin_panel`, Redis và ARQ worker:

- **Backend Module (`apps/api/src/modules/analytics/`)**:
  - `models.py`: `AnalyticsEvent`, `AnalyticsIngestionError`, `CreatorHourlyStat`, `ContentDailyStat`, `PlatformDailyStat`, `AnalyticsAggregationJob`, `AnalyticsExportJob`.
  - `schemas.py`: Request/response DTOs chuẩn `ApiResponse[...]` cho ingestion, creator overview, time-series, content ranking/detail, audience insights, CSV export và admin analytics.
  - `ingestion.py`: `AnalyticsIngestionService` — kiểm tra hợp lệ event batch, whitelist metadata (`position`, `bucket`, `content_type`, `share_type`, `tab`, `query_len`, `duration_bucket`, `from_surface`, `retention_pct`), chặn metadata nhạy cảm (`token`, `password`, `secret`, `auth`, `cookie`, `email`, `phone`, `fingerprint`, `ip_address`), áp dụng rate limit (`120` requests/60s), tách dedup cho sub-threshold bounce vs valid view trong cửa sổ 5 phút, và ghi nhận `AnalyticsIngestionError` khi payload sai.
  - `aggregation.py`: `AnalyticsAggregationService` — rollup idempotent vào `CreatorDailyStat`, `CreatorHourlyStat`, `ContentDailyStat` và `PlatformDailyStat`; theo dõi trạng thái job qua `AnalyticsAggregationJob` (`RUNNING` -> `COMPLETED` hoặc `RETRY_SCHEDULED` -> `FAILED` với backoff `(2**attempts) * 30s`); chuẩn hóa khoảng ngày (`7d`, `28d`, `30d`, `90d`, `12m`, `custom` tối đa 366 ngày) theo `tz_offset` (`-720..+840` phút).
  - `service.py`: `CreatorAnalyticsQueryService` & `AdminAnalyticsService` — kiểm tra quyền sở hữu nội dung (`FORBIDDEN_ANALYTICS_ACCESS` `403` nếu không phải tác giả), tính retention milestones (`0-25%`, `25-50%`, `50-75%`, `75-100%`), surface breakdown và platform DAU/WAU/MAU.
  - `export_service.py`: `AnalyticsExportService` — tạo báo cáo CSV UTF-8 BOM (`utf-8-sig`) qua `StorageAdapter` ở private bucket, cấp URL ký HMAC hết hạn 1 giờ (`sign_local_media_token`) và kiểm tra ACL theo `creator_id` khi tải.
  - `cache.py`: `AnalyticsCache` — cache Redis có TTL ngắn + in-memory fallback khi không có Redis + invalidation theo prefix khi có event mới hoặc rollup xong.
  - `router.py`: 3 routers (`analytics_ingest_router`, `creator_analytics_router`, `admin_analytics_router`) gắn tại `/api/v1`.
- **Database Migration**: `apps/api/alembic/versions/0018_phase14_analytics.py`.
- **Background Worker (`apps/api/src/workers/arq_worker.py`)**: `run_analytics_aggregation_job` và `run_platform_analytics_job`.
- **Frontend (`apps/web/src/`)**:
  - API client: `src/lib/analytics-api.ts`
  - Shared UI components: `src/components/creator/CreatorNav.tsx`, `DateRangeBar.tsx`, `AnalyticsCharts.tsx`
  - Creator routes: `/creator` (Hub mở rộng), `/creator/dashboard`, `/creator/analytics`, `/creator/content`, `/creator/audience`
  - Admin tab: Tab **Platform Analytics** trong `/admin` (`src/app/admin/page.tsx`)

---

## 2. Danh mục Event & Quy tắc Valid View

### A. Event types hỗ trợ (`AnalyticsEventType`)
- Hiển thị & phát lại: `CONTENT_IMPRESSION`, `CONTENT_VIEW`, `VIDEO_PLAY`, `VIDEO_WATCH_DURATION`, `VIDEO_COMPLETION`, `VIDEO_REWATCH`
- Tương tác: `LIKE`, `UNLIKE`, `COMMENT`, `SHARE`, `SAVE`, `UNSAVE`, `CONTENT_CLICK`
- Hồ sơ & vòng đời nội dung: `PROFILE_VISIT`, `FOLLOW`, `UNFOLLOW`, `CONTENT_PUBLISHED`, `CONTENT_DELETED`

### B. Quy tắc tính Valid View (`compute_is_valid_view`)
1. Không tính mọi lần render component thành lượt xem (`0ms` bounce không được tính là valid view).
2. **VIDEO / MIXED**: chỉ tính `is_valid_view = True` khi `watch_duration_ms >= 3000` HOẶC `completion_rate >= 0.1`.
3. **IMAGE / TEXT**: chỉ tính `is_valid_view = True` khi `watch_duration_ms >= 1500` HOẶC `metadata.tab == "detail"`.
4. **Deduplication**: `CONTENT_IMPRESSION`, `CONTENT_VIEW` (tách biệt theo `valid` vs `bounce` để bounce `<3s` không nuốt mất valid view ngay sau đó), và `PROFILE_VISIT` được tự động khử trùng trong bucket 5 phút (`300s`) theo `(event_type, actor_key, target_id, bucket_5m)` hoặc `dedup_key` tường minh.
5. **Rewatch & Unique Viewers**:
   - `unique_viewers`: số cặp `(user_id)` hoặc `(session_id)` duy nhất đã có valid view trong khoảng thời gian.
   - `rewatches`: đếm từ event `VIDEO_REWATCH` (tách biệt hoàn toàn với `views`).

---

## 3. Công thức các Chỉ số Chính

| Chỉ số | Công thức / Định nghĩa backend |
| :--- | :--- |
| **Total Views** | Tổng lượt xem hợp lệ (`is_valid_view = True` + legacy `WatchEvent` `>= 3000ms`) |
| **Unique Viewers** | Số người xem / session duy nhất có valid view |
| **Total Engagement** | `likes + comments + shares + saves` |
| **Engagement Rate** | `total_engagement / views` (hoặc `/ impressions` nếu `views == 0`; `0.0` nếu mẫu số `== 0`) |
| **Average Watch Duration (s)** | `(total_watch_time_ms / 1000) / max(views, 1)` |
| **Completion Rate** | Trung bình `completion_rate` (chuẩn hóa `[0.0, 1.0]`) trên các event video hợp lệ |
| **Rewatch Rate** | `rewatches / max(views, 1)` |
| **Net Follower Growth** | `followers_gained - followers_lost` |
| **Retention Milestones** | Phần trăm viewer giữ chân đạt các ngưỡng `0-25%`, `25-50%`, `50-75%`, `75-100%` |

---

## 4. Quyền riêng tư, Bảo mật & Lưu trữ Dữ liệu (Privacy & Retention)

1. **Chống IDOR/BOLA**:
   - Toàn bộ endpoint `/creator/analytics/*` chỉ trả dữ liệu cho `Post.author_id == current_user.id`.
   - Chi tiết bài viết `/creator/analytics/content/{content_id}` và tải CSV `/creator/analytics/export/{export_id}/download` từ chối `403 FORBIDDEN_ANALYTICS_ACCESS` nếu creator khác truy cập.
   - URL tải CSV yêu cầu chữ ký HMAC còn hạn (`expires`) + xác thực chủ sở hữu đồng thời.
2. **Không suy đoán dữ liệu nhân khẩu học & Không lộ PII**:
   - `/creator/analytics/audience` CHỈ tổng hợp tăng trưởng follower, tỷ lệ người xem quay lại vs người xem mới, và phân bố hoạt động theo 24 giờ trong ngày (UTC+offset). Tuyệt đối không suy đoán hay lưu `age`, `gender`, `country`, `city` khi không có dữ liệu hợp lệ, và không trả danh sách user/email/IP người xem cho creator.
   - CSV Export chỉ chứa số liệu tổng hợp cấp nội dung.
3. **Tích hợp `DataLifecycleService` (`privacy_security/data_lifecycle.py`)**:
   - Chính sách `analytics_raw_events`: lưu giữ event thô tối đa **90 ngày**; `run_retention_cleanup()` tự động xóa `AnalyticsEvent` quá 90 ngày và dọn tệp CSV `AnalyticsExportJob` đã hết hạn.
   - Khi xóa tài khoản (`execute_account_deletion`), `AnalyticsEvent` của người dùng được ẩn danh (`user_id = None`, `session_id = "anonymized"`) và toàn bộ `AnalyticsExportJob` cùng tệp CSV bị thu hồi/xóa khỏi storage.

---

## 5. API Endpoints chính (`/api/v1`)

- `POST /analytics/events` — Nhận batch analytics events (rate limit + whitelist + dedup + error logging)
- `GET /creator/analytics/overview` — KPI tổng quan + chuỗi theo ngày + top nội dung (hỗ trợ `range=7d|28d|30d|90d|12m|custom`, `start_date`, `end_date`, `tz_offset`, `refresh`)
- `POST /creator/analytics/rollup` — Kích hoạt tổng hợp dữ liệu creator thủ công
- `GET /creator/analytics/timeseries` — Chuỗi thời gian theo `granularity=hourly|daily|weekly|monthly`
- `GET /creator/analytics/content` — Bảng xếp hạng & tìm kiếm nội dung (`sort=views|engagement|watch_time|growth|underperforming`, `type=VIDEO|IMAGE|TEXT|MIXED`, `q`, `cursor`, `limit`)
- `GET /creator/analytics/content/{content_id}` — Chi tiết hiệu suất bài viết + retention milestones + phân tích nguồn hiển thị (`surface_breakdown`)
- `GET /creator/analytics/audience` — Tăng trưởng follower, người xem quay lại/mới, khung giờ hoạt động
- `POST /creator/analytics/export`, `GET /creator/analytics/export`, `GET /creator/analytics/export/{export_id}/download` — Tạo, liệt kê và tải báo cáo CSV
- `GET /admin/analytics/overview`, `POST /admin/analytics/aggregate`, `GET /admin/analytics/jobs` — Giám sát DAU/WAU/MAU, sản lượng, lỗi ingestion và hàng đợi aggregation (`admin:overview`)

---

## 6. Kiểm thử & Hạn chế đã biết

- **Backend tests**: `cd apps/api && .\.venv\Scripts\python.exe -m pytest tests\test_prompt15_analytics.py -v`
- **Frontend tests**: `cd apps/web && node --test tests\analytics.test.mjs`
- **Hạn chế / Ghi chú vận hành**:
  - Khi chạy local không có Redis/ARQ worker bật sẵn, dashboard vẫn hoạt động qua fallback DB query & in-memory cache ngắn, và hỗ trợ nút **Tổng hợp / Làm mới** hoặc endpoint `POST /creator/analytics/rollup` (production khuyến nghị chạy định kỳ ARQ job).
  - Trong `ContentDetail`, dữ liệu retention milestones cần tối thiểu các event video có `completion_rate` hoặc `watch_duration_ms`/`video_duration_ms`; nếu nội dung là ảnh/chữ hoặc chưa có event video, API trả `data_availability_note` thay vì dữ liệu giả.
