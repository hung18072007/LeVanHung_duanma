# VYRO AI AGENT SYSTEM — PHASE 0 AUDIT (`docs/AI_AGENT_AUDIT.md`)

Ngày kiểm tra: 2026-12-02  
Repository: `vyro-social` (Nhánh `main`, commit nền `fc008c6`, working tree sạch)

---

## 1. Repository & Infrastructure Audit

| Thành phần | Trạng thái | Bằng chứng thực tế trong Source Code & Tests |
| --- | --- | --- |
| Git & CI/CD | **DONE** | Nhánh `main`, `.github/workflows/ci.yml`, `cd-docker.yml`, `infra/docker/docker-compose.yml` (`Caddyfile`, `api.Dockerfile`, `web.Dockerfile`). |
| Database & Migrations | **DONE** | SQLAlchemy 2.x async (`core_shared/database.py`), Alembic migrations `0001` → `0012_phase8_ai_ecosystem.py`. Hỗ trợ SQLite local dev (`vyro_local.db`) và PostgreSQL prod. |
| Redis & ARQ Workers | **PARTIAL** | `core_shared/redis_client.py`, `workers/arq_worker.py` có `MediaWorkerSettings` (`q:media`) và `AIWorkerSettings` (`q:ai`, hiện mới có `ping_worker`, chưa có job thực thi AI Agent Task). Trên Windows local không chạy Redis/ARQ daemon nền nên cần cơ chế queue fallback an toàn có persistence DB. |
| WebSocket & SSE | **DONE** | `core_shared/ws_manager.py` (one-time WS tickets + Redis pubsub + local fallback) và `StreamingResponse` SSE trong `modules/ai_studio/router.py`. |

---

## 2. Prompt 09 AI Foundation Audit

| Thành phần | Trạng thái | Bằng chứng thực tế |
| --- | --- | --- |
| AI Provider Abstraction | **DONE** | `modules/ai_studio/providers.py` (`vyro_local`, `gemini`, `openai`, `anthropic`, `ollama`), `MODEL_CATALOG`, `list_allowed_models()`. Trên Windows local chưa cấu hình external API keys nên chạy `vyro_local` mặc định (cấu hình key thực qua `.env`). |
| LLM Gateway & Allowlist | **DONE** | `modules/ai_studio/llm_gateway.py` (`resolve_validated_model`, `generate`, `stream`). |
| Chat Engine & Conversations | **DONE** | `AIThread`, `AIMessage`, `AIStudioService` (`/ai/conversations/*`, `/ai/chat`, `/ai/chat/stream`), edit & regenerate. |
| Prompt Registry & Context | **DONE** | `modules/ai_studio/prompts.py` (`AIPromptTemplate`), `context_manager.py` (`build_rolling_context_window`, `update_thread_summary_if_needed`). |
| RAG & Memory | **DONE** | `modules/ai_studio/rag.py` (`AIKnowledgeDoc`, `AIKnowledgeChunk`, embedding vector 64D, phân lập `PUBLIC`/`USER_PRIVATE`/`ADMIN`), `AIUserMemory` (consent-based + privacy check). |
| Security Guardrails & Quotas | **DONE** | `guardrails.py` (`scrub_pii`, `detect_prompt_injection`, `neutralize_document_chunk`), `AIUsageLog`, daily limit, concurrency guard, Admin kill-switch (`ai.enabled`). |
| Legacy Agents & HITL Actions | **PARTIAL** | `modules/ai_studio/agents.py` (`AGENT_SPECS` 8 agents single-turn) + `AIPendingAction` + `/ai/actions/{id}/{confirm,reject}`. Chưa có Multi-Step Task Planner, Execution Engine, Workflow Engine, Approval Center cho Agent Tasks, Idempotency Log và Admin AI Agent Dashboard. |
| Tool Registry | **PARTIAL** | `modules/ai_studio/tools.py` (`TOOL_REGISTRY` 10 tools mới ở mức schema validation, chưa có Unified Tool Execution Engine gọi service thật + idempotency + audit log cho Agent Tasks). |

---

## 3. Ecosystem Integration Audit (Các API/Service Có Thật)

| Module | Service / Facade Có Thật | Khả năng dùng làm Tool cho Agent |
| --- | --- | --- |
| `users_auth` | `UsersAuthService.get_profile`, `User`, `UserPrivacySetting`, `AuthenticatedUser`, `require_roles` | **READY**: `get_own_profile` (chỉ đọc hồ sơ user hiện tại). |
| `ai_studio` | `CreatorAssistantService` (`generate_ideas`, `generate_script`, `generate_captions`, `generate_hashtags`, `generate_calendar`, `rewrite_content`, `generate_video_plan`), `rag.retrieve_knowledge_chunks` | **READY**: Tái sử dụng trực tiếp toàn bộ 7 công cụ Creator + RAG search/retrieve/summarize. |
| `media_pipeline` | `MediaPipelineService.list_user_media`, `get_media_detail`, `get_status` | **READY**: `list_user_media`, `get_media_metadata`, `get_media_status`. |
| `studio` (Video Editor) | `StudioService.create_project`, `list_projects`, `get_project`, `update_timeline`, `ProjectGraphPayload` | **READY**: `create_video_project_draft`, `validate_video_project` (tạo thật `EditorProject` kèm `OverlayNode` subtitle; export MP4 cần user approval & phụ thuộc `ffmpeg`). |
| `social_feed` | `SocialFeedService.create_post` (`DRAFT`/`PUBLISHED`), `get_user_posts`, `SocialFeedFacade` | **READY**: `create_post_draft`, `get_own_posts`, `prepare_post_publication` (publish thật phải qua Human Approval). |
| `notifications` | `NotificationService.create_and_push` | **READY**: Đẩy thông báo khi task hoàn tất hoặc cần phê duyệt. |
| `web_search` bên ngoài | **NOT_STARTED** | Không có external live Web Search API key; `Research Agent` sử dụng Knowledge RAG + AI reasoning và phân biệt rõ thông tin đã xác minh (từ RAG/DB) với suy luận của model. |

---

## 4. Kết luận & Khoảng trống cần triển khai ở Prompt 10

Các thành phần **NOT_STARTED** trước khi bắt đầu Prompt 10:
1. Database schema chuyên dụng cho Agent Platform (`ai_agents`, `ai_tools`, `ai_tasks`, `ai_task_steps`, `ai_workflows`, `ai_approvals`, `ai_tool_executions`, `ai_agent_audit_logs`).
2. `AgentOrchestrator`, `TaskPlanner` (Sequential/Parallel/Conditional + DAG depth & step caps), `ExecutionEngine` (checkpointed + resumable + cancellation + retry), `ResultEvaluator`, `ToolExecutor` (RBAC + idempotency + audit), `ApprovalManager` (expiration + one-time consume + server-side permission revalidation).
3. Tối thiểu 3 Workflow thực thi đa bước (`ai_content_creation`, `ai_video_production_planning`, `ai_content_improvement`) + ARQ job (`run_agent_task_job` trên queue `q:ai`) + fallback nền async an toàn cho local dev.
4. Frontend `/ai/agents` (Dashboard, Agent Task Chat, Live Task Progress, Task Detail, Approval Center) & `/admin/ai-agents` (Agent/Tool/Workflow management, Executions, Analytics, Security Audit).
5. SSE realtime stream `/ai/agent-tasks/{task_id}/events` & pollable DB state synchronization.

## 5. Kế hoạch Triển khai Theo Pha

- **Phase 1–2:** Tạo module `apps/api/src/modules/ai_agents/` (`models.py`, `schemas.py`), tạo Alembic migration `0013_phase9_ai_agents.py`.
- **Phase 3–4:** Xây `registry.py` (Agents, Workflows, Tools catalog), `tool_executor.py` (wrapped real services + idempotency + SSRF/SQL/shell block), `planner.py` (Plan + DAG validation), `evaluator.py` (ResultEvaluator).
- **Phase 5–6:** Xây `engine.py` (Orchestrator + Sequential/Parallel/Conditional execution + Checkpoint + Approval suspension/resume + Cancellation + Budget/Step caps) + `arq_worker.py` (`run_agent_task_job` trên `q:ai`) + `router.py` & `admin_router.py`.
- **Phase 7–8:** Xây Frontend `/ai/agents` (`VYROAgentCenter`), `/admin/ai-agents`, liên kết điều hướng từ `/ai`, `/ai/creator`, `/admin`.
- **Phase 9:** Tests toàn diện (Backend `pytest` + Frontend `node --test` + `typecheck/lint/build` + Live Browser E2E Chromium) và cập nhật 9 tài liệu Prompt 10.
