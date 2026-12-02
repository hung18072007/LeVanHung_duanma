# VYRO AI SYSTEM AUDIT REPORT (PROMPT 09 — PHASE 0)

**Ngày kiểm tra:** 2026-12-02  
**Branch:** `main` (`2e4a735`)

---

## 1. Existing Modules (Đã có thực tế trong source code)
- **Backend (`apps/api/src/modules/ai_studio/`)**:
  - `models.py`: 5 bảng (`ai_threads`, `ai_messages`, `ai_pending_actions`, `ai_knowledge_docs`, `ai_usage_logs`) từ migration `0005_phase4_ai_studio.py`.
  - `llm_gateway.py`: Gọi non-streaming HTTP cho Gemini (`generateContent`) và OpenAI (`chat/completions`) khi có API key; fallback `vyro-heuristic-v1`.
  - `guardrails.py`: `scrub_pii()` (ẩn email, SĐT VN, dãy 12–19 số) và `detect_prompt_injection()`.
  - `rag.py`: Truy xuất từ khóa đơn giản (`WORD_RE` overlap) trên toàn bộ `ai_knowledge_docs`.
  - `agents.py`: 8 `AGENT_SPECS` (`content`, `video`, `caption`, `hashtag`, `creator`, `analytics`, `support`, `moderation`) + `AIPendingAction` (HITL).
  - `router.py` & `service.py`: `/ai/agents`, `/ai/threads`, `/ai/threads/{id}/messages`, `/ai/threads/{id}/chat`, `/ai/actions/...`.
  - `admin_panel/router.py`: `/admin/ai/overview` và `/admin/ai/config` (bật/tắt `ai.enabled` và đổi `ai.daily_request_limit`).
- **Frontend (`apps/web/src/app/ai/`)**:
  - `/ai/chat`: Giao diện chat cơ bản nối `/ai/threads`, chưa có `/ai` route, chưa hỗ trợ Markdown table/code, chưa có Rename/Pin/Archive/Search/Regenerate/Edit/Stop streaming/Model selector/Attachments/Memory UI.
  - `/ai/studio`: Giao diện invoke 8 Agent & duyệt HITL `AIPendingAction`.
- **Tests**: `apps/api/tests/test_phase4_ai.py` (3 tests pass).

## 2. Missing Modules & Gaps (Còn thiếu hoặc chưa hoàn chỉnh)
1. **Streaming thật sự**: `stream_chat_events()` trong `ai_studio/service.py` hiện gọi `chat_in_thread()` xong toàn bộ rồi mới tách chữ giả lập `delta`, chưa stream token thực từ Gemini SSE / OpenAI SSE / Anthropic SSE / Ollama NDJSON.
2. **AI Provider Abstraction chuẩn**: Thiếu interface `AIProviderAdapter`, thiếu adapter **Anthropic** và **Local LLM (Ollama)**, thiếu healthcheck provider, model allowlist theo năng lực (`chat`, `writing`, `reasoning`, `vision`, `fast`, `cost_efficient`), và thiếu cấu hình budget/timeout/concurrent limits.
3. **Conversation Management đầy đủ**: Thiếu trường `provider`, `model`, `status` (`ACTIVE`/`ARCHIVED`), `is_pinned`, `summary_text` trên thread; thiếu API `/ai/conversations/*`, `/ai/chat`, `/ai/chat/stream`, chỉnh sửa tin nhắn user, regenerate response, tìm kiếm và phân trang cursor/offset.
4. **Prompt Registry & Context Window**: System prompt đang hardcode inline trong `service.py`; chưa có quản lý phiên bản prompt, context token budget hay auto-summary khi hội thoại dài.
5. **Creator Assistant chuyên biệt (`/ai/creator`)**: Chưa có endpoint & giao diện multi-tab cho Idea Generator, Script Writer (hook/opening/scenes/VO/CTA), Caption Generator (7 loại + tone), Hashtag Generator (Broad/Niche/Topic/Brand), Content Calendar (7/14/30 ngày lưu DB), Content Rewriter và Video Content Planner kết nối sang `/studio/video-editor` & `/create`.
6. **Knowledge Base & RAG phân quyền**: `AIKnowledgeDoc` chưa có `owner_id`, `visibility` (`PUBLIC` vs `USER_PRIVATE`), chưa có bảng `ai_knowledge_chunks`, chưa có API upload/ingest/xóa tài liệu, chưa tách dữ liệu theo user.
7. **Multimodal & Memory & Tool Registry**: Chưa có `AIUserMemory` có consent xem/sửa/xóa rõ ràng; chưa có Attachment/Image understanding adapter gắn `MediaAsset`; chưa có Controlled Tool Registry độc lập chuẩn Prompt 10.
8. **Usage Cost & Admin AI Dashboard**: `AIUsageLog` thiếu `request_id`, `latency_ms`, `status`; Admin thiếu thống kê theo model/provider/error rate/latency/health và thiếu UI Dashboard chi tiết.

## 3. Reusable Components
- Auth & RBAC: `get_current_user`, `require_roles`, `UsersFacade`.
- Media & Storage: `MediaFacade`, `StorageAdapter`, `MediaAsset` (Prompt 06).
- Creative Integration: `EditorProject` (`/studio/video-editor`), `setCreateHandoff` (`/create`).
- Guardrails & Audit: `scrub_pii`, `detect_prompt_injection`, `SystemConfig`, `AuditLog`, `rate_limiter`.

## 4. Technical Risks & Mitigations
- **Không có API key thật trong `.env` local**: Tuyệt đối không giả lập response AI bên ngoài dưới mác OpenAI/Gemini; chỉ bật model ngoài khi API key tương ứng tồn tại, đồng thời hỗ trợ **Ollama Local LLM** và **VYRO Built-in Workspace Mode** được khai báo minh bạch trên model selector (`provider: vyro_local`) để hệ thống vẫn kiểm thử/vận hành an toàn.
- **SQLite dev vs PostgreSQL `pgvector` prod**: Sử dụng cột `embedding_json` tương thích cả SQLite & PostgreSQL và cosine similarity thuần Python khi chưa nối extension `pgvector` native, sẵn sàng index `pgvector` trên PostgreSQL 16.
- **Chi phí & Abuse**: Áp dụng rate limit theo phút + quota ngày/tháng phân theo role/tier + concurrent request guard + không đưa secret xuống frontend (`NEXT_PUBLIC_*`).

## 5. Implementation Plan (Phases 1–7)
- **Phase 1–2**: AI Provider Architecture (`base`, `gemini`, `openai`, `anthropic`, `ollama`, `local`), Prompt Registry, Context Manager, Real SSE Streaming, Migration `0012_phase8_ai_ecosystem` (`ai_conversations` upgrades on `ai_threads`, `ai_messages` metadata, `ai_knowledge_chunks`, `ai_user_memories`, `ai_content_calendars`, `ai_usage_logs` metrics, `ai_prompt_templates`).
- **Phase 3–4–5–6**: `/ai/conversations`, `/ai/chat/stream`, `/ai/creator/*`, `/ai/knowledge/documents`, `/ai/memories`, `/ai/usage/*`, `/admin/ai/*`, Controlled Tool Registry & Multimodal Image/Doc adapter.
- **Phase 7**: Frontend `/ai` (and `/ai/chat`), `/ai/creator`, `/admin` AI Tab, full Pytest + Node tests + Playwright E2E + 9 Documentation files.

## 6. Definition of Done
- Toàn bộ endpoint mới và cũ đều pass kiểm thử bảo mật (ownership/anti-IDOR, prompt injection, RAG isolation, PII scrub, quota, no API key exposure).
- Real streaming SSE hoạt động cùng nút Stop generating, Regenerate, Edit user message.
- Creator Studio (`/ai/creator`) có đủ 7 công cụ cấu trúc rõ ràng, lưu Content Calendar và handoff sang `/studio/video-editor` hoặc `/create`.
- Báo cáo trung thực từng provider/model nào cần API key thật khi deploy.
