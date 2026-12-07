# VYRO Global Search Architecture

## 1. Tổng quan kiến trúc

Hệ thống tìm kiếm toàn nền tảng của VYRO được xây dựng trực tiếp trong kiến trúc **FastAPI Modular Monolith** qua module `apps/api/src/modules/discovery_search/`, kết hợp đồng bộ với các module `users_auth`, `social_feed`, `media_pipeline`, `recommendations` và `trust_safety`.

```text
Frontend Search UI (/search, Autocomplete, /explore, /explore/tags/[tag])
  │
  ▼
FastAPI Search & Discovery Routers (/api/v1/search*, /hashtags*, /explore*, /users/me/*)
  │
  ▼
Query Processing (query_processor.py)
  ├─ Unicode NFC Normalization
  ├─ Vietnamese Diacritic Folding (strip_vietnamese_diacritics / fold_for_matching)
  ├─ Tokenization & Prefix Detection (#hashtag / @handle)
  └─ Typo Tolerance (edit_distance_le_one cho token >= 4 ký tự)
  │
  ▼
Search Services & PostgreSQL / SQLite Storage (service.py, explore_recs.py)
  ├─ User/Creator Search (users + user_profiles.creator_category + user_privacy_settings)
  ├─ Post / Video / Image Search (posts + media_assets + hashtags + post_hashtags)
  ├─ Comment Search (post_comments + parent post moderation/visibility check)
  ├─ Optional Vector Boost (tái sử dụng PostEmbedding + embed_text)
  └─ SearchCache (Redis TTL + in-memory fallback + prefix invalidation)
  │
  ▼
Permission, Privacy & Safety Filter
  ├─ Bidirectional Block Exclusion (get_blocked_user_ids)
  ├─ Muted Author Filtering (get_muted_post_author_ids)
  ├─ Private Profile & Post Visibility Filtering
  └─ Moderation Gate (moderation_status == "APPROVED", deleted_at IS NULL)
  │
  ▼
Ranking Engine (ranking.py) → Paginated Results (GlobalSearchResponseOut)
```

## 2. Cấu trúc Module Backend

| Thành phần | Tệp mã nguồn | Vai trò chính |
|---|---|---|
| Models | `apps/api/src/modules/discovery_search/models.py` | 9 bảng mới + Alembic `0016_phase12_search_discovery` |
| Query Processor | `apps/api/src/modules/discovery_search/query_processor.py` | Chuẩn hóa tiếng Việt có dấu / không dấu, tokenization, typo tolerance |
| Ranking Engine | `apps/api/src/modules/discovery_search/ranking.py` | Hàm chấm điểm tách biệt cho User, Post/Video và Hashtag |
| Trending Engine | `apps/api/src/modules/discovery_search/trending.py` | Tính xu hướng theo cửa sổ `1h`/`6h`/`24h`/`7d`, chống spam (`SpamEvent`) |
| Search Service | `apps/api/src/modules/discovery_search/service.py` | Tìm kiếm toàn cục, gợi ý, lịch sử riêng tư, hashtag detail & follow |
| Explore & Recs | `apps/api/src/modules/discovery_search/explore_recs.py` | Bảng `/explore`, cá nhân hóa, diversity cap, feedback & analytics |
| Cache Layer | `apps/api/src/modules/discovery_search/cache.py` | Cache Redis + fallback TTL bộ nhớ kèm `invalidate_prefixes` |
| API Router | `apps/api/src/modules/discovery_search/router.py` | Toàn bộ endpoint `/search*`, `/explore*`, `/hashtags*`, `/users/me/*`, `/admin/*` |

## 3. Thiết kế Database & Chỉ mục (Migration `0016_phase12_search_discovery`)

- Mở rộng `user_profiles` với cột `creator_category VARCHAR(50)` để hỗ trợ phân loại và lọc nhà sáng tạo.
- Bổ sung 9 bảng chuyên biệt:
  1. `search_documents`: Chỉ mục tài liệu thống nhất (`doc_type`, `target_id`, `raw_text`, `normalized_text`, `tokens_json`, `popularity_score`, `is_public`, `moderation_status`). Trên PostgreSQL tự động tạo chỉ mục GIN `to_tsvector('simple', raw_text)`.
  2. `search_history`: Lưu lịch sử tìm kiếm riêng tư theo từng `user_id`.
  3. `search_queries`: Thống kê truy vấn tổng hợp (không lưu thông tin định danh cá nhân) cho mục phổ biến & zero-result analytics.
  4. `search_click_events`: Ghi nhận lượt nhấp kết quả (hữu ích cho đánh giá chất lượng ranking).
  5. `user_interests`: Lưu `preferred_topics_json`, `hidden_topics_json`, `hidden_post_ids_json`, `hidden_creator_ids_json`, `language_preference`.
  6. `user_followed_hashtags`: Lưu danh sách `#hashtag` mà người dùng theo dõi.
  7. `recommendation_impressions`: Ghi nhận hiển thị đề xuất (chống lặp quá nhiều trong 24h).
  8. `recommendation_feedback`: Ghi nhận phản hồi (`NOT_INTERESTED`, `HIDE`, `HIDE_TOPIC`, `MORE_LIKE_THIS`).
  9. `trending_snapshots`: Lưu ảnh chụp xu hướng theo cửa sổ thời gian.

## 4. Lý do giữ PostgreSQL + Redis (Chưa tách Elasticsearch/OpenSearch)

Ở quy mô MVP và giai đoạn phát triển hiện tại, kiến trúc PostgreSQL Full-text Search (`to_tsvector` + GIN index) kết hợp chuẩn hóa không dấu tiếng Việt, optional vector cosine từ `PostEmbedding` và tầng cache Redis đáp ứng tốt độ trễ tìm kiếm mà không làm tăng chi phí vận hành hạ tầng hay đồng bộ cụm tìm kiếm rời rạc.
