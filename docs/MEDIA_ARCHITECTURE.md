# VYRO SOCIAL — MEDIA ARCHITECTURE

## 1. Cấu trúc Module (`apps/api/src/modules/media_pipeline/`)
Media System được tách trách nhiệm rõ ràng trong kiến trúc Modular Monolith:

```text
apps/api/src/modules/media_pipeline/
├── models.py          # MediaAsset, MediaUploadPart, MediaVariant, MediaProcessingJob
├── schemas.py         # UploadInitOut, MediaStatusOut, MediaVariantOut, MediaDeliveryOut
├── validation.py      # State machine guard, Magic-byte MIME inspection, ClamAV INSTREAM scanner
├── image_service.py   # EXIF transpose/strip + WebP responsive variants (large/medium/thumbnail/small)
├── video_service.py   # FFprobe metadata probe + safe FFmpeg MP4/360p/HLS transcoding with timeouts
├── cdn.py             # CDNDeliveryService (Immutable public CDN + Private signed/authorized URL)
├── processor.py       # Pipeline orchestrator & idempotent variant upserts
├── service.py         # Upload lifecycle, quota enforcement, multipart abort/resume, delivery & delete
├── router.py          # REST APIs (/api/v1/media/* & /api/v1/users/me/media)
└── facade.py          # Internal interface cho social_feed & users_auth
```

## 2. Media Lifecycle & State Machine
```text
INITIATED / UPLOADING (Quarantine Bucket)
  │  Complete multipart -> verify object_exists
  ▼
QUEUED -> PROCESSING (Worker / BackgroundTask)
  ├─ Scan malware (ClamAV INSTREAM nếu cấu hình)
  ├─ Inspect Magic Bytes + Decode Pillow / Probe FFprobe
  ├─ Thất bại -> FAILED hoặc REJECTED (xóa quarantine, cấm chuyển về READY)
  └─ Thành công -> Upload variants vào Public hoặc Private bucket -> Xóa Quarantine -> READY
```

## 3. Database Schema (`0010_phase6_media_hardening.py`)
- **`media_assets`**: Quản lý metadata, `visibility` (`PUBLIC`/`PRIVATE`), `scan_status`, `width`, `height`, `aspect_ratio`, `duration_ms`, `completed_at`, `deleted_at`.
- **`media_variants`**: Ràng buộc `UNIQUE(media_id, variant_type)` bảo đảm retry worker không tạo bản ghi trùng lặp.
- **`media_processing_jobs`**: Theo dõi job type, `attempts`, `error_message`, `started_at`, `completed_at`.
- **`media_upload_parts`**: Lưu checkpoint ETag & kích thước từng chunk cho resumable upload.
