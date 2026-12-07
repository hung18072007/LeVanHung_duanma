# VYRO Search Ranking & Vietnamese Query Processing

Tài liệu mô tả cơ chế xử lý từ khóa và chấm điểm xếp hạng được cài đặt trong `apps/api/src/modules/discovery_search/query_processor.py` và `ranking.py`.

## 1. Xử lý truy vấn tiếng Việt (`query_processor.py`)

Trước khi so khớp, mọi truy vấn đi qua `process_search_query(raw_query)`:

1. **Chuẩn hóa Unicode NFC & Trim**: `normalize_unicode` loại bỏ khoảng trắng thừa và giới hạn tối đa 120 ký tự.
2. **Nhận diện tiền tố**: Phân biệt `#hashtag` (`is_hashtag_query`) và `@handle` (`is_handle_query`) nhưng vẫn giữ `folded_no_hash` để so khớp linh hoạt.
3. **Bỏ dấu tiếng Việt (`strip_vietnamese_diacritics` / `fold_for_matching`)**:
   - Dùng NFD decomposition loại bỏ dấu thanh (`Mn`) và chuyển `đ`/`Đ` thành `d`/`D`.
   - Ví dụ: truy vấn `"cong nghe AI"` khớp trực tiếp với bio hoặc caption `"Công nghệ AI tại Việt Nam"`.
4. **Tách token & chống lỗi gõ nhẹ**: `extract_tokens` tách từ khóa sạch giữ thứ tự; `edit_distance_le_one` cho phép sai khác tối đa 1 ký tự với từ có độ dài `>= 4` để hạn chế khớp nhầm.

## 2. Chiến lược Ranking tách biệt theo thực thể (`ranking.py`)

VYRO tách riêng logic xếp hạng cho User, Post/Video và Hashtag thay vì dùng một công thức chung gây nhiễu.

### 2.1. Xếp hạng User / Creator (`score_user_match`)
- **Khớp chính xác username**: `+120.0` (đảm bảo gõ đúng `@username` luôn đứng đầu).
- **Username prefix / substring**: `+75.0` / `+42.0`.
- **Display name** (exact / prefix / substring, không phân biệt dấu): `+65.0` / `+45.0` / `+28.0`.
- **Full name / Creator category / Bio**: `+24.0` / `+18.0` / `+14.0`.
- **Multi-token & Typo 1 ký tự**: `+8.0` mỗi token prefix, `+4.0` mỗi token sai 1 ký tự.
- Nếu điểm liên quan từ khóa `<= 0.0` → loại bỏ ngay (`return 0.0`).
- **Tín hiệu phụ (không lấn át relevance)**: `is_verified` (`+6.0`), `is_following` (`+5.0`), mutual followers (`min(4.0, count * 1.2)`), và `min(8.0, log1p(followers_count) * 1.1)` để tài khoản lớn không chèn ép kết quả khớp chính xác.

### 2.2. Xếp hạng Post & Video (`score_post_match`)
- **Khớp văn bản caption** (`exact_lower`: `+34.0`, `folded`: `+28.0`, từng token exact/prefix/substring: `+12.0` / `+8.0` / `+5.0`).
- **Khớp Hashtag**: Exact tag `+30.0`, substring `+16.0`, token prefix `+10.0`.
- **Khớp tên Creator**: `+14.0`.
- Nếu không khớp text, hashtag và `similarity_bonus <= 0.05` → trả về `0.0`.
- **Độ mới (Recency)**: `18.0 / (1.0 + age_hours / 36.0)`.
- **Chất lượng tương tác (chống vanity metric bằng hàm logarit có trần)**:
  - `min(12.0, log1p(likes_count) * 1.4)`
  - `min(10.0, log1p(views_count) * 0.9)`
  - `min(8.0, log1p(comments_count + bookmarks_count * 2) * 1.2)`
- **Cá nhân hóa nhẹ**: `+6.0` nếu đang follow tác giả, `+5.0` nếu tag nằm trong `preferred_topics`, và tối đa `+10.0` từ độ tương đồng vector ngữ nghĩa (`PostEmbedding`).

### 2.3. Xếp hạng Hashtag (`score_hashtag_match`)
- Exact match (`+100.0`), prefix (`+65.0`), substring (`+35.0`); ngoài ra hỗ trợ so khớp bỏ khoảng trắng (`q_compact`) cho cụm từ tiếng Việt có dấu cách (`+80.0` exact, `+50.0` prefix, `+25.0` substring), cộng thêm `min(15.0, trend_score * 0.5)` và `min(10.0, log1p(posts_count) * 1.5)`.
