import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class AdminOverviewOut(BaseModel):
    total_users: int
    total_posts: int
    open_reports: int
    total_media_assets: int
    total_media_bytes: int


class AdminUserItemOut(BaseModel):
    id: uuid.UUID
    email: str
    username: str
    display_name: str
    role: str
    status: str
    is_verified: bool
    created_at: datetime


class UpdateUserStatusRequest(BaseModel):
    status: Literal["ACTIVE", "SUSPENDED", "BANNED"]
    is_verified: bool | None = None
    suspended_days: int | None = Field(default=None, ge=1, le=365)
    reason: str = Field(min_length=3, max_length=500)


class AdminReportItemOut(BaseModel):
    id: uuid.UUID
    reporter_id: uuid.UUID | None
    source: str
    target_type: str
    target_id: uuid.UUID
    reason_code: str
    description: str | None
    status: str
    resolution_note: str | None
    created_at: datetime


class ResolveReportRequest(BaseModel):
    decision: Literal["DISMISSED", "REMOVE_TARGET", "SUSPEND_TARGET_USER", "BAN_TARGET_USER"]
    resolution_note: str = Field(min_length=3, max_length=500)


class AdminDeleteReasonRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class SystemConfigItemOut(BaseModel):
    config_key: str
    config_value_json: dict[str, Any]
    description: str
    updated_at: datetime


class UpdateSystemConfigRequest(BaseModel):
    config_value_json: dict[str, Any]
    reason: str = Field(min_length=3, max_length=500)


class AuditLogItemOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None
    action: str
    target_type: str
    target_id: str
    diff_json: dict[str, Any]
    reason: str | None
    ip_address: str | None
    created_at: datetime


class AdminAIOverviewOut(BaseModel):
    ai_enabled: bool
    daily_request_limit: int
    total_requests_24h: int
    total_tokens_24h: int
    estimated_cost_usd_24h: float
    pending_actions_count: int
    by_agent: dict[str, int]


class AdminUpdateAIConfigRequest(BaseModel):
    enabled: bool | None = None
    daily_request_limit: int | None = Field(default=None, ge=1, le=5000)
    reason: str = Field(min_length=3, max_length=500)


class AdminStorageSummaryOut(BaseModel):
    total_assets: int
    total_bytes: int
    by_status: dict[str, int]
    stale_orphan_count: int
    stale_orphan_bytes: int


class AdminStorageCleanupRequest(BaseModel):
    include_failed: bool = True
    reason: str = Field(default="Dọn dẹp tệp media quá hạn/lỗi", min_length=3, max_length=300)


class AdminStorageCleanupOut(BaseModel):
    cleaned: int
    cleaned_count: int
    freed_bytes: int


class AdminPayoutItemOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    amount: int
    destination_info: str
    status: str
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class AdminResolvePayoutRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT"]
    review_note: str = Field(min_length=3, max_length=300)
