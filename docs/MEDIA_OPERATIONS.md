# VYRO SOCIAL — MEDIA OPERATIONS & TROUBLESHOOTING (WINDOWS POWERSHELL)

## 1. Khởi động hạ tầng Docker (PostgreSQL 16 + Redis 7 + MinIO + Workers)
```powershell
Set-Location "d:\Dữ Liệu C\Untitled\vyro-social"
docker compose -f infra/docker/docker-compose.yml up -d --build
```

## 2. Chạy Migration & Local Dev Server (Windows PowerShell)
```powershell
# Kiểm tra FFmpeg / FFprobe
ffmpeg -version
ffprobe -version

# Nâng cấp Database tới revision 0010_phase6_media_hardening
Set-Location "d:\Dữ Liệu C\Untitled\vyro-social\apps\api"
$env:DATABASE_URL = "sqlite+aiosqlite:///./vyro_local.db"
$env:PYTHONPATH = "src"
.\.venv\Scripts\alembic.exe upgrade head

# Khởi động FastAPI
.\.venv\Scripts\uvicorn.exe main:app --host 127.0.0.1 --port 8000

# Khởi động ARQ Media Worker (khi có Redis)
.\.venv\Scripts\arq.exe workers.arq_worker.MediaWorkerSettings
```

## 3. Kiểm thử Pipeline
```powershell
# Backend Media Tests
Set-Location "d:\Dữ Liệu C\Untitled\vyro-social\apps\api"
$env:PYTHONPATH = "src"
.\.venv\Scripts\pytest.exe tests\test_prompt06_media.py -v

# Frontend Media Tests
Set-Location "d:\Dữ Liệu C\Untitled\vyro-social\apps\web"
node --test tests\media-pipeline.test.mjs
```

## 4. Troubleshooting
- **Lỗi `ffmpeg_not_installed` trong `variants`:** Máy chưa có `ffmpeg` trên `PATH`; cài FFmpeg hoặc cấu hình `FFMPEG_PATH` / `FFPROBE_PATH` trong `.env`.
- **Upload trả `410 UPLOAD_SESSION_EXPIRED`:** Phiên upload quá 24h hoặc đã bị `cleanup_expired_uploads_job` dọn dẹp; khởi tạo phiên mới.
- **Lỗi `409 MEDIA_IN_USE` khi xóa media:** Media đang được bài viết sử dụng; hãy xóa hoặc cập nhật bài viết trước.
