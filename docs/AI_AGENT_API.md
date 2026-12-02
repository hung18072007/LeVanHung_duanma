# VYRO AI Agent Platform API Reference (`/api/v1`)

Tất cả endpoint yêu cầu JWT Bearer Token (`Authorization: Bearer <access_token>`) và trả chuẩn `ApiResponse[T]`.

## 1. Agents & Tools Discovery

- `GET /api/v1/ai/agents?autonomous=true|false`: Liệt kê Agent Registry (mặc định trả cả 7 Autonomous Agents Prompt 10 + 8 Legacy HITL Agents Prompt 04; dùng `?autonomous=true` cho `/ai/agents`).
- `GET /api/v1/ai/agents/{agent_id}`: Chi tiết Agent theo slug `name` hoặc UUID.
- `GET /api/v1/ai/agent-tools`: Danh sách 24 Controlled Tools kèm `risk_level`, `requires_approval`, `idempotent`, `enabled`.

## 2. Tasks, Planning & Realtime Execution

- `POST /api/v1/ai/agent-tasks`: Tạo & lập kế hoạch DAG cho mục tiêu tự nhiên (`goal`, `workflow_slug?`, `model?`, `context?`, `run_async?`).
- `GET /api/v1/ai/agent-tasks?status=...`: Danh sách tác vụ của user hiện tại kèm `progress_pct`.
- `GET /api/v1/ai/agent-tasks/{task_id}`: Chi tiết task + `steps` + `approvals` + `tool_executions`.
- `GET /api/v1/ai/agent-tasks/{task_id}/plan`: Kế hoạch DAG đã tạo.
- `GET /api/v1/ai/agent-tasks/{task_id}/steps`: Danh sách từng bước và kết quả.
- `GET /api/v1/ai/agent-tasks/{task_id}/events`: Luồng SSE realtime (`task_created`, `plan_generated`, `step_started`, `step_completed`, `approval_required`, `task_completed`, `task_failed`, `task_canceled`).
- `POST /api/v1/ai/agent-tasks/{task_id}/cancel`: Hủy tác vụ đang chờ hoặc đang chạy.
- `POST /api/v1/ai/agent-tasks/{task_id}/resume`: Khôi phục tác vụ sau gián đoạn dựa trên DB checkpoint & idempotency.

## 3. Approval Center & Workflows

- `GET /api/v1/ai/approvals?status=...`: Danh sách yêu cầu phê duyệt của user.
- `POST /api/v1/ai/approvals/{approval_id}/approve`: Phê duyệt & tiếp tục chạy bước chờ.
- `POST /api/v1/ai/approvals/{approval_id}/reject`: Từ chối hành động rủi ro cao.
- `GET /api/v1/ai/workflows` & `GET /api/v1/ai/workflows/{workflow_id}`: Danh sách & chi tiết 3 Workflow chuẩn.
- `POST /api/v1/ai/workflows/{workflow_id}/execute`: Chạy trực tiếp một Workflow theo input schema.

## 4. Admin AI Agent Operations (`/api/v1/admin`)

- `GET /api/v1/admin/ai-agents`, `POST /api/v1/admin/ai-agents`, `PATCH /api/v1/admin/ai-agents/{agent_id}`
- `GET /api/v1/admin/ai-tools`, `PATCH /api/v1/admin/ai-tools/{tool_name}`
- `GET /api/v1/admin/ai-workflows`, `PATCH /api/v1/admin/ai-workflows/{workflow_id}`
- `GET /api/v1/admin/ai-agent-executions`: Lịch sử thực thi toàn hệ thống (ẩn prompt riêng tư).
- `GET /api/v1/admin/ai-agent-analytics`: Tổng hợp số lượng task, trạng thái, tokens, chi phí, thống kê phê duyệt và `ai_agent_audit_logs`.
