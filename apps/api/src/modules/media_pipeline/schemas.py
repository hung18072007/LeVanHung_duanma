import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class UploadInitRequest(BaseModel):
    media_kind: str = Field(pattern="^(VIDEO|IMAGE|AVATAR|COVER|DOCUMENT|AUDIO)$")
    filename: str = Field(min_length=1, max_length=255)
    declared_mime: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)
    sha256_hash: str | None = Field(default=None, min_length=64, max_length=64)
    visibility: Literal["PUBLIC", "PRIVATE"] = "PUBLIC"


class UploadPartUrlOut(BaseModel):
    part_number: int
    url: str
    expires_in: int


class UploadInitOut(BaseModel):
    media_id: uuid.UUID
    upload_session_id: uuid.UUID
    upload_id: str
    upload_method: Literal["multipart_presigned", "local_chunk"]
    chunk_size_bytes: int
    total_parts: int
    expires_at: datetime
    upload_urls: list[UploadPartUrlOut]


class UploadPartCheckpointRequest(BaseModel):
    part_number: int = Field(ge=1)
    etag: str = Field(min_length=1, max_length=128)
    size_bytes: int = Field(gt=0)


class UploadResumeOut(BaseModel):
    media_id: uuid.UUID
    status: str
    uploaded_parts: list[int]
    missing_part_urls: list[UploadPartUrlOut]


class CompletePartItem(BaseModel):
    part_number: int = Field(ge=1)
    etag: str = Field(min_length=1, max_length=128)


class UploadCompleteRequest(BaseModel):
    parts: list[CompletePartItem] = Field(min_length=1)


class UploadCompleteOut(BaseModel):
    media_id: uuid.UUID
    status: str
    poll_url: str


class MediaVariantOut(BaseModel):
    variant_type: str
    mime_type: str
    file_size: int
    width: int | None = None
    height: int | None = None
    bitrate_kbps: int | None = None
    codec: str | None = None
    url: str | None = None


class MediaStatusOut(BaseModel):
    media_id: uuid.UUID
    media_kind: str
    status: str
    visibility: str = "PUBLIC"
    scan_status: str = "PENDING"
    progress_pct: int
    size_bytes: int = 0
    hls_manifest_url: str | None = None
    mp4_fallback_url: str | None = None
    public_url: str | None = None
    thumbnail_url: str | None = None
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    aspect_ratio: str | None = None
    variants: dict[str, Any] = Field(default_factory=dict)
    variant_items: list[MediaVariantOut] = Field(default_factory=list)
    failure_reason: str | None = None
    created_at: datetime | None = None


class MediaDeliveryOut(BaseModel):
    media_id: uuid.UUID
    visibility: str
    url: str
    thumbnail_url: str | None = None
    hls_manifest_url: str | None = None
    mp4_fallback_url: str | None = None
    cache_control: str
    is_signed: bool
    expires_in: int | None = None
