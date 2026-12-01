import uuid
from typing import Any

from pydantic import BaseModel, Field


class UploadInitRequest(BaseModel):
    media_kind: str = Field(pattern="^(VIDEO|IMAGE|AVATAR|COVER|DOCUMENT)$")
    filename: str = Field(min_length=1, max_length=255)
    declared_mime: str = Field(min_length=3, max_length=100)
    size_bytes: int = Field(gt=0)
    sha256_hash: str | None = Field(default=None, min_length=64, max_length=64)


class UploadPartUrlOut(BaseModel):
    part_number: int
    url: str
    expires_in: int


class UploadInitOut(BaseModel):
    media_id: uuid.UUID
    chunk_size_bytes: int
    total_parts: int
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


class MediaStatusOut(BaseModel):
    media_id: uuid.UUID
    media_kind: str
    status: str
    progress_pct: int
    hls_manifest_url: str | None = None
    mp4_fallback_url: str | None = None
    public_url: str | None = None
    thumbnail_url: str | None = None
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    variants: dict[str, Any] = Field(default_factory=dict)
    failure_reason: str | None = None
