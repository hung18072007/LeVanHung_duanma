# VYRO AI Agent Operations & Worker Runbook

## 1. Background Execution & ARQ Workers

- Queue `q:ai` trong `apps/api/src/workers/arq_worker.py` (`AIWorkerSettings`) đăng ký `run_agent_task_job(ctx, task_id_str, user_role)`.
- Khi `run_async=True`:
  - Nếu Redis/ARQ sẵn sàng, `AgentOrchestrator._try_enqueue_arq` đẩy job vào `q:ai`.
  - Nếu chạy local dev không có Redis daemon, fallback an toàn sang FastAPI `BackgroundTasks` (`_run_agent_task_background`) vẫn ghi checkpoint đầy đủ vào PostgreSQL/SQLite.

## 2. Khởi chạy trên Windows / PowerShell

```powershell
# 1. Chạy migration mới nhất (0013_phase9_ai_agents)
cd "d:\Dữ Liệu C\Untitled\vyro-social\apps\api"
$env:DATABASE_URL="sqlite+aiosqlite:///./vyro_local.db"
$env:PYTHONPATH="src"
.\.venv\Scripts\alembic.exe upgrade head

# 2. Chạy Backend API
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000

# 3. Chạy AI ARQ Worker (khi triển khai có Redis)
.\.venv\Scripts\arq.exe workers.arq_worker.AIWorkerSettings

# 4. Build & Chạy Frontend
cd "d:\Dữ Liệu C\Untitled\vyro-social\apps\web"
npm run build
npm run start -- --hostname 127.0.0.1 --port 3000
```

## 3. Giám sát & Xử lý Sự cố Quản trị (`/admin/ai-agents`)

- Tạm tắt khẩn cấp một Agent hoặc Tool có lỗi bằng công tắc trên `/admin/ai-agents`.
- Tạm tắt toàn bộ hệ thống AI bằng nút Kill-Switch tại `/admin` (Tab `AI & Storage`).
- Kiểm tra `Audit Logs` để truy vết mọi lần gọi tool thất bại, hành động từ chối phê duyệt và thay đổi cấu hình của Admin.
