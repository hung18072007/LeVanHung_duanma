# VYRO AI API Reference (`/api/v1`)

Tất cả endpoint AI yêu cầu JWT Bearer Token (`Authorization: Bearer <access_token>`) và trả về chuẩn `ApiResponse[T]` (`{ success, data, error, meta }`), ngoại trừ SSE Stream (`text/event-stream`).

## 1. Models & Tools Discovery

- `GET /api/v1/ai/models`: Danh sách model trong allowlist, `default_provider`, `default_model`, `available`, `supports_vision`, `supports_video`.
- `GET /api/v1/ai/tools`: Danh sách 10 tool trong `TOOL_REGISTRY` kèm quyền `accessible`.

## 2. Conversations & Chat

- `POST /api/v1/ai/conversations`: Tạo hội thoại mới (`title`, `agent_type`, `model`).
- `GET /api/v1/ai/conversations?status=ACTIVE|ARCHIVED&q=...&limit=50&offset=0`: Danh sách hội thoại (ưu tiên ghim lên đầu).
- `GET /api/v1/ai/conversations/{conversation_id}`: Chi tiết hội thoại.
- `PATCH /api/v1/ai/conversations/{conversation_id}`: Đổi tên (`title`), ghim (`is_pinned`), lưu trữ (`status`), đổi `model`, bật/tắt `memory_enabled`.
- `DELETE /api/v1/ai/conversations/{conversation_id}`: Xóa hội thoại thuộc sở hữu user.
- `GET /api/v1/ai/conversations/{conversation_id}/messages`: Lịch sử tin nhắn.
- `POST /api/v1/ai/chat`: Gửi tin nhắn (`conversation_id` tùy chọn; tự tạo nếu bỏ trống; hỗ trợ `stream=false|true`).
- `POST /api/v1/ai/chat/stream`: Luồng SSE (`event: meta` -> `event: delta` -> `event: done` / `event: error`).
- `PATCH /api/v1/ai/messages/{message_id}`: Chỉnh sửa tin nhắn user & tự động tạo lại câu trả lời (`regenerate=true`).
- `POST /api/v1/ai/messages/{message_id}/regenerate`: Tạo lại câu trả lời assistant gần nhất.

## 3. Creator Assistant Studio (7 Tools)

- `POST /api/v1/ai/creator/ideas`
- `POST /api/v1/ai/creator/scripts`
- `POST /api/v1/ai/creator/captions`
- `POST /api/v1/ai/creator/hashtags`
- `POST /api/v1/ai/creator/calendar` & `GET /api/v1/ai/creator/calendars`
- `POST /api/v1/ai/creator/rewrite`
- `POST /api/v1/ai/creator/video-plan`

## 4. Knowledge RAG, Memory & Usage

- `POST /api/v1/ai/knowledge/documents`, `GET /api/v1/ai/knowledge/documents`, `GET /api/v1/ai/knowledge/documents/{doc_id}`, `DELETE /api/v1/ai/knowledge/documents/{doc_id}`
- `GET /api/v1/ai/memories`, `POST /api/v1/ai/memories`, `DELETE /api/v1/ai/memories/{memory_id}`
- `GET /api/v1/ai/usage/me`, `GET /api/v1/ai/usage/limits`

## 5. Legacy Phase 4 Agents & Admin AI Ops

- `GET /api/v1/ai/agents`, `POST /api/v1/ai/agents/{agent_name}/invoke`, `/ai/actions/*`, `/ai/threads/*` (giữ tương thích 100%).
- Admin (`ADMIN` / `SUPER_ADMIN`): `GET /api/v1/admin/ai/overview`, `PATCH /api/v1/admin/ai/config`, `GET /api/v1/admin/ai/usage`, `GET /api/v1/admin/ai/providers`, `GET /api/v1/admin/ai/health`.
