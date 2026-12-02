# VYRO AI System Architecture

## 1. Tổng quan Kiến trúc

Hệ thống **VYRO AI Chatbot & AI Creator Assistant** được xây dựng trực tiếp trong Modular Monolith FastAPI (`apps/api/src/modules/ai_studio`) và Next.js App Router (`apps/web/src/app/ai`), tái sử dụng toàn bộ hệ thống xác thực JWT + RBAC (`users_auth`), Media Pipeline (`media`), Social Feed (`social_feed`) và Admin Operations (`admin_panel`).

## 2. Thành phần Backend (`apps/api/src/modules/ai_studio`)

| Module | Vai trò |
| --- | --- |
| `providers.py` | Provider Abstraction Layer (`AIProviderAdapter`) cho `vyro_local`, `gemini`, `openai`, `anthropic`, `ollama`; bảng Model Catalog & Allowlist |
| `llm_gateway.py` | Điều phối gọi `generate()` / `stream()`, kiểm tra allowlist & cấu hình API key trên máy chủ, fallback có kiểm soát |
| `prompts.py` | System Prompt Registry phiên bản hóa (`AIPromptTemplate` DB + `DEFAULT_PROMPTS` fallback) |
| `context_manager.py` | Cửa sổ ngữ cảnh trượt (rolling window) + tóm tắt hội thoại dài (`AIThread.summary_text`) |
| `guardrails.py` | Scrub PII (`scrub_pii`), phát hiện Prompt Injection (`detect_prompt_injection`), vô hiệu hóa chỉ thị ẩn trong RAG (`neutralize_document_chunk`) |
| `rag.py` | Chuẩn hóa tài liệu, chunking (`chunk_document_text`), tạo embedding vector (`compute_text_embedding`) và truy xuất phân lập quyền (`PUBLIC` / `USER_PRIVATE` / `ADMIN`) |
| `tools.py` | Controlled Tool Registry gồm 10 tool chuẩn hóa Pydantic schema & kiểm soát RBAC (`TOOL_REGISTRY`) |
| `creator_service.py` | `CreatorAssistantService` cho 7 công cụ Creator Studio + lưu `AIContentCalendar` |
| `agents.py` | Bảo toàn 8 AI Agents & HITL Actions từ Giai đoạn 4 |
| `service.py` | `AIStudioService` quản lý hội thoại, SSE streaming, multimodal attachments, consent memory, quota & usage |
| `router.py` | REST + SSE routes `/api/v1/ai/*` |

## 3. Lược đồ Cơ sở dữ liệu (Migration `0012_phase8_ai_ecosystem`)

- `ai_threads`: Lưu hội thoại (`provider`, `model`, `status`, `is_pinned`, `summary_text`, `memory_enabled`, `metadata_json`, `updated_at`)
- `ai_messages`: Lưu lịch sử tin nhắn (`role`, `content`, `content_type`, `attachments_json`, `structured_data`, `provider_used`, `model_used`, `tokens_in`, `tokens_out`)
- `ai_knowledge_docs` & `ai_knowledge_chunks`: Tài liệu & đoạn chia nhỏ kèm `embedding_json` và `visibility`
- `ai_user_memories`: Ghi nhớ sở thích/phong cách theo sự đồng ý (`consented=True`) của từng user
- `ai_prompt_templates`: Quản lý phiên bản system prompt trên database
- `ai_content_calendars`: Lưu kế hoạch nội dung 7/14/30 ngày của Creator
- `ai_usage_logs`: Ghi nhận `request_id`, `provider`, `model`, `tokens_in`, `tokens_out`, `estimated_cost_usd`, `latency_ms`, `status`
- `ai_pending_actions`: Cổng xác nhận Human-in-the-Loop cho hành động thay đổi dữ liệu

## 4. Kiến trúc Frontend (`apps/web`)

- `/ai` & `/ai/chat`: `VYROAIChatWorkspace` — sidebar lịch sử (tìm kiếm, ghim, đổi tên, lưu trữ, xóa), Welcome suggestions, Markdown/Tables/Code renderer, chọn Model, đính kèm Media/Tài liệu, SSE streaming thực với nút Dừng (`AbortController`), quản lý Memory & RAG Drawer.
- `/ai/creator`: Studio 7 công cụ (Ý tưởng, Kịch bản, Caption, Hashtags, Lịch nội dung, Kế hoạch Dựng video, Viết lại), kết nối handoff trực tiếp sang `/create` và `/studio/video-editor`.
- `/ai/studio`: Giao diện 8 Specialized Agents & hàng đợi xác nhận HITL.
- `/admin` (Tab AI & Storage): Theo dõi thống kê 7d/30d, độ trễ TB, tỷ lệ lỗi, trạng thái khỏe của từng provider và công tắc khẩn cấp Kill-Switch.
