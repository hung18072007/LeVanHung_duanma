# VYRO ANTI-SPAM & ABUSE PREVENTION SYSTEM

## 1. Kiến trúc phát hiện đa tín hiệu
Kết hợp:
- **Sliding Window Rate Limiting** (`core_shared/rate_limit.py` dùng Redis sorted set, fallback bộ nhớ khi dev local) trên các endpoint nhạy cảm: đăng nhập, quên mật khẩu, follow, like, comment, share, gửi tin nhắn, báo cáo, khiếu nại.
- **Behavioral & Content Signals (`trust_safety/anti_spam.py`):**
  - `HASHTAG_SPAM`: phát hiện vượt ngưỡng > 10 hashtag trên một nội dung.
  - `LINK_SPAM`: phát hiện chèn nhiều URL bất thường (>= 3 link).
  - `DUPLICATE_CONTENT`: phát hiện băm nội dung SHA-256 lặp lại trong cửa sổ 300 giây của cùng tài khoản.
  - Theo dõi velocity event (`MASS_FOLLOW`, `MASS_LIKE`, `COMMENT_BURST`, `DM_BURST`, `API_ABUSE`).

## 2. Nguyên tắc tránh khóa oan
- Không bao giờ tự động khóa tài khoản từ một tín hiệu đơn lẻ.
- Điểm rủi ro (`risk_score` `0.0..1.0`) cộng dồn có kiểm soát theo lịch sử sự kiện trong 1 giờ gần nhất (`SpamEvent`).
- Thang phản ứng lũy tiến: `LOGGED` -> `RATE_LIMITED` / `COOLDOWN` -> `CHALLENGE_REQUIRED` / `HUMAN_REVIEW` (tạo `ModerationTask` cho kiểm duyệt viên xem xét).
