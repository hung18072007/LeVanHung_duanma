# PROMPT 13 — BÁO CÁO TRIỂN KHAI VYRO GLOBAL SEARCH, SMART DISCOVERY & RECOMMENDATION ENGINE

## 1. Tóm tắt kiến trúc đã xây dựng

Hệ thống tìm kiếm toàn nền tảng, khám phá thông minh và đề xuất nội dung cho **VYRO Social Ecosystem** đã được triển khai trực tiếp trên FastAPI Modular Monolith (`apps/api/src/modules/discovery_search/`) và Next.js 15 (`apps/web/src/app/search`, `/explore`, `/explore/tags/[tag]`), kế thừa nguyên vẹn authentication, privacy, Trust & Safety (`block/mute/restrict`, moderation), Media Service, Social Feed và module `recommendations` hiện có.

## 2. Những module & tệp đã thêm mới / nâng cấp

### Backend (`apps/api`)
- `apps/api/src/modules/discovery_search/models.py`: 9 bảng mới (`search_documents`, `search_history`, `search_queries`, `search_click_events`, `user_interests`, `user_followed_hashtags`, `recommendation_impressions`, `recommendation_feedback`, `trending_snapshots`).
- `apps/api/alembic/versions/0016_phase12_search_discovery.py`: Migration nâng cấp DB kèm `creator_category` trên `user_profiles` và chỉ mục GIN `to_tsvector('simple', raw_text)` trên PostgreSQL (tương thích SQLite).
- `apps/api/src/modules/users_auth/models.py`, `schemas.py`, `service.py`: Bổ sung `creator_category`.
- `apps/api/src/modules/discovery_search/query_processor.py`: Chuẩn hóa Unicode NFC, bỏ dấu tiếng Việt (`strip_vietnamese_diacritics`, `fold_for_matching`), tokenization, nhận diện `#/@`, typo tolerance 1 ký tự (`edit_distance_le_one`).
- `apps/api/src/modules/discovery_search/ranking.py`: Hàm xếp hạng tách biệt cho User (`score_user_match`), Post/Video (`score_post_match`), Hashtag (`score_hashtag_match`, hỗ trợ khớp cụm từ tiếng Việt bỏ dấu cách).
- `apps/api/src/modules/discovery_search/cache.py`: `SearchCache` dùng Redis kèm fallback TTL bộ nhớ và `invalidate_prefixes`.
- `apps/api/src/modules/discovery_search/trending.py`: `TrendingEngine` hỗ trợ cửa sổ `1h`/`6h`/`24h`/`7d`, phạt spam qua `SpamEvent` và trùng lặp nội dung, fallback trung thực `"Phổ biến & Mới nhất"` khi `< 3` bài (`has_sufficient_data=false`).
- `apps/api/src/modules/discovery_search/service.py`: `DiscoverySearchService` cho tìm kiếm toàn cục (`all`, `users`, `creators`, `posts`, `videos`, `images`, `hashtags`, `comments`), autocomplete, lịch sử tìm kiếm riêng tư, thống kê click, hashtag detail & follow.
- `apps/api/src/modules/discovery_search/explore_recs.py`: `ExploreRecommendationService` cho `/explore`, `/explore/recommended`, diversity cap (tối đa 2 bài/creator và 3 bài/hashtag chính), feedback (`NOT_INTERESTED`, `HIDE`, `HIDE_TOPIC`, `MORE_LIKE_THIS`), interest reset & admin analytics.
- `apps/api/src/modules/discovery_search/router.py` & `apps/api/src/main.py`: Gắn toàn bộ router `/api/v1/search*`, `/hashtags*`, `/explore*`, `/users/me/search-history*`, `/users/me/followed-hashtags`, `/users/me/interests`, `/recommendations/{post_id}/feedback`, `/admin/search/analytics`, `/admin/trending/analytics`.
- Tích hợp xóa cache tự động tại `social_feed/service.py`, `users_auth/service.py`, và `trust_safety/enforcement.py`.

### Frontend (`apps/web`)
- `apps/web/src/lib/discovery-api.ts` & `discovery-helpers.ts`: Typed API client hỗ trợ `AbortSignal` và các hàm xử lý/chuẩn hóa tham số tìm kiếm.
- `apps/web/src/components/discovery/DiscoveryThumb.tsx`: Component hiển thị ảnh thu nhỏ kèm fallback văn bản khi ảnh lỗi.
- `apps/web/src/app/search/page.tsx`: Thanh tìm kiếm toàn cục + dropdown autocomplete debounce, 7 tab tìm kiếm, bộ lọc (`sort`, `days`, `category`, `verified_only`), theo dõi creator trực tiếp, lịch sử tìm kiếm riêng tư, click tracking và phân trang cursor.
- `apps/web/src/app/explore/page.tsx`: Bộ chọn cửa sổ xu hướng (`1 giờ`, `6 giờ`, `24 giờ`, `7 ngày`), hashtag thịnh hành, nhà sáng tạo đề xuất, nội dung gợi ý kèm nút feedback (`MORE_LIKE_THIS`, `NOT_INTERESTED`), và modal tùy chỉnh/đặt lại sở thích.
- `apps/web/src/app/explore/tags/[tag]/page.tsx`: Trang chi tiết `#hashtag` với nút theo dõi hashtag, hashtag liên quan và chế độ sắp xếp `top`/`recent`.
- `apps/web/src/components/shell/AppShell.tsx`: Liên kết trực tiếp các hashtag thịnh hành ở Right Panel tới `/explore/tags/[tag]`.

## 3. Tài liệu đã hoàn thiện trong `docs/`
1. `docs/PROMPT_13_AUDIT.md`
2. `docs/GLOBAL_SEARCH_ARCHITECTURE.md`
3. `docs/SEARCH_API.md`
4. `docs/SEARCH_RANKING.md`
5. `docs/DISCOVERY_ENGINE.md`
6. `docs/RECOMMENDATION_ENGINE.md`
7. `docs/TRENDING_ENGINE.md`
8. `docs/SEARCH_PRIVACY.md`
9. `docs/PROMPT_13_IMPLEMENTATION_REPORT.md`

## 4. Kết quả kiểm chứng thực tế

- **Backend**:
  - `ruff format --check src tests`: 143 files đạt chuẩn.
  - `ruff check src tests`: `All checks passed!`.
  - `mypy src`: `Success: no issues found in 125 source files`.
  - `pytest -v` (`apps/api/tests/`): **62 passed, 0 failed** (bao gồm 4 integration tests chuyên sâu mới trong `tests/test_prompt13_search_discovery.py` và toàn bộ hồi quy Prompt 01–12).
- **Frontend**:
  - `node --test tests\*.test.mjs`: **40 passed, 0 failed** (bao gồm 3 unit tests mới trong `tests/discovery-search.test.mjs`).
  - `npm run typecheck`: 0 lỗi TypeScript.
  - `npm run lint`: `No ESLint warnings or errors`.
  - `npm run build`: Biên dịch thành công 39/39 routes bao gồm `/search`, `/explore`, `/explore/tags/[tag]`.
- **Live Browser E2E (`http://127.0.0.1:3000` + `http://127.0.0.1:8000`)**:
  - Đã kiểm thử thực tế trên trình duyệt headless viewport Desktop (`1440x900`) và Mobile (`390x844`): `/explore`, `/explore/tags/vyro`, `/search` (autocomplete dropdown, bộ lọc, 7 tabs, kiểm tra không tràn ngang trên mobile) — **0 lỗi console, 0 lỗi mạng HTTP 4xx/5xx ngoài ý muốn**.
  - Ghi chú: Sau lần kiểm tra trình duyệt, đã bổ sung nhanh `DiscoveryThumb` (fallback khi URL thumbnail cũ không tải được) và đổi `<input type="text">` trên `/search` để bỏ biểu tượng xóa trùng của trình duyệt, đồng thời chạy lại toàn bộ `node --test`, `typecheck`, `lint`, `next build` đạt `0` lỗi.
