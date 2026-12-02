# VYRO AI Agent Security Architecture

## 1. Phân lập Quyền & Ownership (Anti-IDOR)

- Mọi truy vấn `AITask`, `AITaskStep`, `AIApproval`, `AIToolExecution` và luồng SSE `/ai/agent-tasks/{id}/events` đều xác minh `task.user_id == current_user.id`.
- Mỗi Tool thực thi trong đúng `AuthenticatedUser` context; không chấp nhận `target_user_id` tùy ý từ prompt để đọc hay sửa dữ liệu người khác.

## 2. Phòng vệ Tool Nguy hiểm & SSRF (`modules/ai_agents/security.py`)

Hàm `block_dangerous_tool_payload(payload)` quét đệ quy mọi chuỗi trong tham số trước khi gọi dịch vụ:
- **Chặn SQL tùy ý**: `DROP/TRUNCATE/ALTER TABLE`, `DELETE FROM`, `UNION ALL SELECT`, `INSERT INTO`, `; --`.
- **Chặn Shell / Code tùy ý**: `rm -rf /`, `subprocess.`, `os.system`, `eval(`, `exec(`, `__import__`, `powershell.exe`, `cmd.exe`, `/bin/sh`, `/bin/bash`.
- **Chặn Path Traversal**: `../..`, `/etc/passwd`, `C:\Windows\System32`.
- **Chặn SSRF**: Kiểm tra scheme HTTP/HTTPS và từ chối `localhost`, `.internal`, loopback, link-local (`169.254.169.254`), dải IP private RFC1918.

## 3. Chống Prompt Injection & Phân biệt Tri thức

- Kế thừa `guardrails.py` từ Prompt 09 (`scrub_pii`, `detect_prompt_injection`, `neutralize_document_chunk`).
- Tài liệu RAG hay nội dung người dùng không thể sửa `allowed_tools` của Agent hay vượt qua `TaskPlanner.validate_plan()`.
- `ResultEvaluator.evaluate_task()` đính kèm `verified_sources` và `epistemic_note` tách bạch dữ kiện xác minh (RAG/DB) khỏi phần sáng tạo của mô hình.

## 4. Kiểm soát Chi phí & Tài nguyên

- Giới hạn số bước/tác vụ: `AI_AGENT_MAX_STEPS = 12`
- Giới hạn tác vụ đồng thời/user: `AI_AGENT_MAX_CONCURRENT_TASKS = 3`
- Giới hạn thời gian chạy tác vụ: `AI_AGENT_TASK_TIMEOUT_SECONDS = 180`
- Ngân sách tối đa/tác vụ: `AI_AGENT_MAX_BUDGET_USD = 2.0`
- Tôn trọng công tắc khẩn cấp Admin Kill-Switch (`SystemConfig["ai.enabled"]`).
