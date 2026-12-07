# PROMPT 13 AUDIT — VYRO GLOBAL SEARCH, SMART DISCOVERY & RECOMMENDATION ENGINE

**Ngày audit:** 2026-12-03  
**Branch:** `main` (commit `a5d0024`)  
**Phương pháp:** Đối chiếu trực tiếp `apps/api/src`, `apps/web/src`, Alembic migrations (`0001`–`0015`) và schema `wyro_local.db`.

---

## 1. Bảng kiểm tra hiện trạng (Prompt 01–12)

| Module | Existing | Incomplete | Missing | Action |
|---|---|---|---|---|
| **Global Search API (`/search`)** | `GET /api/v1/search` (`social_feed/router.py`), `ILIKE` cơ bản trên `username`, `display_name`, `caption`, `hashtags` | Chỉ tìm `all/users/posts/hashtags`, chưa tìm `bio`, `full_name`, `comments`, `images`, `videos` tách biệt; chỉ sort theo `engagement_score` | `GET /search/users`, `/search/posts`, `/search/videos`, `/search/hashtags`, `sort` (`relevant`, `recent`, `viewed`, `liked`), filter verified/category/date, cursor pagination | Giữ tương thích `GET /search` và xây module `modules/discovery_search/` chuẩn hóa toàn diện |
| **Query Processing & Vietnamese Normalization** | `.strip()[:100]` | — | Chuẩn hóa Unicode NFC, bỏ dấu tiếng Việt song song giữ khớp chính xác, prefix/exact ranking, tokenization | Xây `query_processor.py` hỗ trợ khớp chính xác + không dấu tiếng Việt (`cong nghe AI` ↔ `công nghệ AI`) |
| **Search Ranking Engine** | `engagement_score` trên `Post`, `trend_score` trên `Hashtag` | — | Tách ranking User vs Video/Post vs Hashtag (Exact -> Prefix -> Relevance -> Recency -> Quality -> Follow) | Xây `ranking.py` tách theo loại tìm kiếm + lọc spam/moderation |
| **Autocomplete & Cache** | — | — | `GET /search/suggestions`, Redis caching tách theo ngữ cảnh, TTL & invalidation | Triển khai autocomplete gợi ý users, hashtags, lịch sử cá nhân & popular queries |
| **Search History & Analytics** | `localStorage` ở `/search` trên Frontend | Không đồng bộ đa thiết bị, không riêng tư DB | Bảng `search_history`, `search_queries`, `search_click_events`, API `/users/me/search-history`, `/admin/search/analytics` | Triển khai bảng & API bảo mật riêng tư lịch sử tìm kiếm |
| **Hashtag Discovery** | `hashtags`, `post_hashtags`, `GET /hashtags/trending`, `/hashtags/search`, `/hashtags/{tag}/posts` | Chưa có metadata/related tags, chưa follow hashtag, rank theo tổng tích lũy | `GET /hashtags/{tag}`, `POST/DELETE /hashtags/{tag}/follow`, `user_followed_hashtags`, `/explore/tags/[tag]` | Mở rộng hashtag discovery + chống spam hashtag |
| **Smart Discovery (`/explore`)** | `apps/web/src/app/explore/page.tsx` gọi `/hashtags/trending` + `/feed/for-you` | Chỉ có 1 lưới feed chung, chưa phân nhóm Trending/Recommended/Creators/Topics/Cursor | `GET /explore`, `/explore/trending`, `/explore/recommended`, `/explore/creators`, `/explore/topics` | Xây Discovery APIs & nâng cấp `/explore` + trang `/explore/tags/[tag]` |
| **Trending Engine** | Cột `hashtags.trend_score` cập nhật khi đăng bài | Chưa có time windows (`1h`, `6h`, `24h`, `7d`), chưa chống spam/bot burst từ `SpamEvent` | Bảng `trending_snapshots`, bộ tính toán theo cửa sổ thời gian thực tế, `GET /admin/trending/analytics` | Triển khai `trending.py` dùng dữ liệu DB thật, không tạo xu hướng giả khi ít dữ liệu |
| **Recommendation Engine** | `modules/recommendations/` (`PostEmbedding` 64D feature hashing, `UserInterestProfile`, `/recommendations/for-you`, `/rebuild`) | Chưa kết hợp `user_mutes`, `user_interests` tường minh, negative feedback, diversity cap per-creator/per-tag | `user_interests`, `recommendation_impressions`, `recommendation_feedback`, `POST /recommendations/{id}/feedback`, `GET/PATCH /users/me/interests` | Kế thừa `PostEmbedding` & `UserInterestProfile` (không tạo embedding giả), thêm diversity & feedback controls |
| **PostgreSQL Full-Text / pgvector** | `JSONType` vector trong SQLite/Postgres | `pgvector` extension chưa được bật trên Postgres/SQLite local | Chỉ mục PostgreSQL FTS/GIN tùy chọn trong migration & search index columns | Dùng `search_documents` + normalized text index tương thích cả SQLite dev và PostgreSQL FTS/GIN |
| **Trust & Safety Filter** | `UserBlock`, `UserMute`, `UserRestriction`, `moderation_status` | `social_feed.search` mới lọc `blocked`, chưa lọc `muted` khỏi discovery & comment search | Lọc đồng bộ block, mute, restrict, `moderation_status=APPROVED`, tài khoản `SUSPENDED/BANNED/PRIVATE` | Áp dụng bộ lọc an toàn thống nhất cho mọi endpoint Search, Autocomplete & Explore |

---

## 2. Kết luận kiến trúc triển khai Prompt 13
1. Không cài Elasticsearch/OpenSearch vì PostgreSQL FTS + GIN/Trigram + Redis + `search_documents` đã đáp ứng vượt nhu cầu MVP và giữ đồng bộ SQLite dev.
2. Kế thừa trực tiếp `recommendations` (`PostEmbedding`, `UserInterestProfile`, `embedder.py`), `social_feed` (`Post`, `Comment`, `Hashtag`, `WatchEvent`), `users_auth` (`UsersFacade`), và `trust_safety` (`SpamEvent`, `UserMute`, `UserRestriction`).
3. Giữ nguyên tương thích ngược `GET /api/v1/search`, `GET /api/v1/hashtags/*`, `GET /api/v1/recommendations/*` để không ảnh hưởng các test Prompt 01–12.
