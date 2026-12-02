# VYRO AI Agent System Architecture

## 1. Tổng quan Kiến trúc

Hệ thống **VYRO Autonomous AI Agent System** được xây dựng dưới dạng module `apps/api/src/modules/ai_agents` trong FastAPI Modular Monolith và tích hợp trực tiếp với `ai_studio` (Prompt 09), `studio` (Video Editor), `social_feed`, `media_pipeline`, `notifications` và `workers/arq_worker.py`.

## 2. Thành phần Cốt lõi

| Component | File | Trách nhiệm |
| --- | --- | --- |
| **Agent Orchestrator & Execution Engine** | `engine.py` | Phân tích mục tiêu, lập kế hoạch, thực thi DAG theo nhóm wave, checkpoint DB, tạm dừng tại Approval, phục hồi sau restart (`/resume`), hủy tác vụ (`/cancel`), phát SSE realtime. |
| **Task Planner** | `planner.py` | Chuyển đổi mục tiêu tự nhiên hoặc `workflow_slug` thành `TaskPlan` DAG có giới hạn bước (`ai_agent_max_steps=12`), kiểm tra phụ thuộc, agent/tool allowlist. |
| **Result Evaluator** | `evaluator.py` | Đánh giá cấu trúc JSON, độ đầy đủ đầu ra từng bước (`needs_refinement` khi score < 85), tổng hợp đánh giá epistemic phân biệt dữ kiện xác minh (RAG/DB) với suy luận AI. |
| **Agent, Tool & Workflow Registry** | `registry.py` | Định nghĩa 7 Autonomous Agents, 24 Real Tools và 3 Initial Workflows; đồng bộ idempotent xuống DB (`ensure_agent_platform_seeded`). |
| **Controlled Tool Executor** | `tool_executor.py` | Thực thi mọi tool trong ngữ cảnh user: Schema + Security check -> RBAC -> Approval check & consume -> Idempotency (`ai_tool_executions`) -> Gọi service thật -> Audit Log. |
| **Security Guardrails** | `security.py` | Chặn SQL injection, shell/Python code execution, path traversal, SSRF private IP và kiểm tra permission scope. |
| **Database Models & Migration** | `models.py`, `0013_phase9_ai_agents.py` | 8 bảng chuẩn hóa (`ai_agents`, `ai_tools`, `ai_workflows`, `ai_tasks`, `ai_task_steps`, `ai_approvals`, `ai_tool_executions`, `ai_agent_audit_logs`). |

## 3. Giao diện Người dùng & Quản trị

- `/ai/agents`: VYRO AI Agent Center — Dashboard thống kê, Agent Task Composer, Workflow Launcher, Live DAG Progress & Approval Center.
- `/admin/ai-agents`: Admin AI Agent Governance — Bật/tắt Agent, Tool, Workflow; xem lịch sử execution ẩn danh nội dung nhạy cảm; analytics & security audit logs.
