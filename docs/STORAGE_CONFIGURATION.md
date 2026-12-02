# VYRO SOCIAL — STORAGE CONFIGURATION (MINIO / CLOUDFLARE R2 / S3)

## 1. Storage Adapter (`core_shared/storage.py`)
`StorageAdapter` cung cấp interface thống nhất (`upload_file`, `download_to_path`, `delete_object`, `object_exists`, `get_object_size`, `generate_presigned_upload_url`, `generate_presigned_download_url`, `create_multipart_upload`, `complete_multipart_upload`, `abort_multipart_upload`, `list_parts`) tách rời hoàn toàn business logic khỏi nhà cung cấp lưu trữ.

## 2. Chiến lược 3 Bucket
- **`S3_QUARANTINE_BUCKET` (`vyro-quarantine`)**: Chứa tệp thô vừa upload; **cấm truy cập công khai**.
- **`S3_PUBLIC_BUCKET` (`vyro-public`)**: Chỉ nhận media `PUBLIC` đã đạt trạng thái `READY`.
- **`S3_PRIVATE_BUCKET` (`vyro-private`)**: Chứa media `PRIVATE`, chỉ đọc qua authorization & URL có thời hạn.

## 3. Cấu hình Local MinIO & Production Cloudflare R2
- **Local Docker (`infra/docker/docker-compose.yml`):**
```env
STORAGE_BACKEND=s3
S3_ENDPOINT_URL=http://minio:9000
S3_ACCESS_KEY=vyro_minio_admin
S3_SECRET_KEY=vyro_minio_secret_123
S3_REGION=auto
CDN_PUBLIC_BASE_URL=http://localhost:9000/vyro-public
```
- **Cloudflare R2 (Production):** Đặt `STORAGE_BACKEND=s3`, `S3_ENDPOINT_URL=https://<account_id>.r2.cloudflarestorage.com`, `S3_REGION=auto`, và `CDN_PUBLIC_BASE_URL=https://cdn.vyro.social` (trỏ custom domain vào bucket `vyro-public`, không public `vyro-quarantine` hay `vyro-private`).
- **Local Dev không Docker:** Đặt `STORAGE_BACKEND=local`, `LOCAL_STORAGE_DIR=./local_storage`.
