# VYRO AI Usage, Quotas & Cost Governance

## 1. Ghi nhận Telemetry (`ai_usage_logs`)

Mỗi request AI (Chatbot, SSE Stream, Creator Tool, Agent) ghi lại một bản ghi trong `ai_usage_logs`:
- `user_id`, `request_id` (UUID)
- `agent_name` (`chatbot`, `creator_ideas`, `creator_script`, `creator_caption`, `creator_hashtags`, `creator_calendar`, `creator_rewrite`, `creator_video_plan`, ...)
- `provider` & `model`
- `tokens_in`, `tokens_out`
- `estimated_cost_usd` (tính theo bảng giá trong `MODEL_CATALOG`)
- `latency_ms` & `status` (`SUCCESS` | `FAILED`)

## 2. Hạn mức Người dùng (`GET /api/v1/ai/usage/me` & `/limits`)

- **Daily User Limit**: Mặc định `AI_DAILY_USER_LIMIT=50` (hoặc cấu hình động qua `SystemConfig["ai.daily_request_limit"]`; tài khoản `ADMIN` / `SUPER_ADMIN` được nhân 4 lần).
- **Concurrency Limit**: `AI_MAX_CONCURRENT_REQUESTS=3` yêu cầu đồng thời/user.
- **Output Token Cap**: `AI_MAX_OUTPUT_TOKENS=1200`.
- **Attachment Cap**: Tối đa 4 đính kèm/tin nhắn; ảnh tối đa 4MB, tài liệu văn bản cắt ngưỡng an toàn.
- **Monthly Budget Limit**: `AI_MONTHLY_BUDGET_LIMIT=25.0` USD.

## 3. Giám sát Quản trị (`/admin` -> Tab AI & Storage)

Quản trị viên (`ADMIN` / `SUPER_ADMIN`) theo dõi trực tiếp qua:
- `GET /api/v1/admin/ai/overview`: Thống kê 24h, pending HITL, trạng thái bật/tắt.
- `GET /api/v1/admin/ai/usage?days=30`: Tổng request hôm nay / 7 ngày / 30 ngày, tổng tokens, độ trễ trung bình (`avg_latency_ms`), tỷ lệ lỗi (`error_rate_pct`), chuỗi dữ liệu theo ngày (`daily_series`), phân tích `by_provider` & `by_model`.
- `GET /api/v1/admin/ai/providers` & `/health`: Trạng thái cấu hình & kết nối thực tế của 5 provider (`vyro_local`, `gemini`, `openai`, `anthropic`, `ollama`).
- `PATCH /api/v1/admin/ai/config`: Bật/tắt khẩn cấp toàn bộ hệ thống AI (Kill-switch) có ghi Audit Log.
