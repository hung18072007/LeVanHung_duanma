import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

InteractionAudience = Literal["EVERYONE", "FOLLOWERS", "FOLLOWING", "MUTUAL", "NOBODY"]
FollowAudience = Literal["EVERYONE", "NOBODY"]
ContentVisibility = Literal["PUBLIC", "FOLLOWERS", "PRIVATE"]


class ExtendedPrivacySettingsOut(BaseModel):
    is_private_account: bool
    who_can_comment: InteractionAudience
    who_can_message: InteractionAudience
    who_can_mention: InteractionAudience = "EVERYONE"
    who_can_tag: InteractionAudience = "EVERYONE"
    who_can_follow: FollowAudience = "EVERYONE"
    who_can_add_to_group: InteractionAudience = "EVERYONE"
    show_liked_posts: bool
    show_online_status: bool
    show_activity_status: bool = True
    show_followers_list: bool = True
    show_following_list: bool = True
    allow_profile_discovery: bool = True
    default_post_visibility: ContentVisibility = "PUBLIC"
    allow_ai_memory: bool
    allow_personalized_feed: bool


class MfaStatusOut(BaseModel):
    is_enabled: bool
    enabled_at: datetime | None = None
    last_verified_at: datetime | None = None
    recovery_codes_remaining: int = 0


class MfaSetupRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)


class MfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str
    issuer: str = "VYRO"


class MfaVerifySetupRequest(BaseModel):
    code: str = Field(min_length=6, max_length=12)


class MfaVerifySetupOut(BaseModel):
    enabled: bool
    recovery_codes: list[str]


class MfaDisableRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)
    code: str = Field(min_length=6, max_length=16)


class MfaRecoveryRegenerateRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)
    code: str = Field(min_length=6, max_length=12)


class MfaLoginChallengeRequest(BaseModel):
    challenge_token: str = Field(min_length=16)
    code: str = Field(min_length=6, max_length=16)


class ChangeEmailRequest(BaseModel):
    current_password: str | None = Field(default=None, max_length=128)
    new_email: str = Field(min_length=5, max_length=255)

    @field_validator("new_email")
    @classmethod
    def check_new_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Địa chỉ email không hợp lệ.")
        return cleaned


class ChangeEmailResponse(BaseModel):
    verification_sent: bool
    new_email: str
    expires_at: datetime
    dev_otp_preview: str | None = None


class VerifyEmailChangeRequest(BaseModel):
    token: str = Field(min_length=4, max_length=64)


class ChangeUsernameRequest(BaseModel):
    current_password: str | None = Field(default=None, max_length=128)
    new_username: str = Field(min_length=3, max_length=30)


class RevokeAllSessionsRequest(BaseModel):
    keep_current: bool = True


class SecurityEventOut(BaseModel):
    id: uuid.UUID
    event_type: str
    severity: str
    outcome: str
    device_summary: str | None = None
    ip_address: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


ExportSection = Literal[
    "profile",
    "posts",
    "comments",
    "likes",
    "bookmarks",
    "follows",
    "search_history",
    "conversations_metadata",
    "ai_data",
    "media_references",
    "security_events",
]


def _default_export_sections() -> list[ExportSection]:
    return [
        "profile",
        "posts",
        "comments",
        "likes",
        "bookmarks",
        "follows",
        "search_history",
        "conversations_metadata",
        "ai_data",
        "media_references",
        "security_events",
    ]


class DataExportCreateRequest(BaseModel):
    include_sections: list[ExportSection] = Field(default_factory=_default_export_sections)


class DataExportOut(BaseModel):
    id: uuid.UUID
    status: str
    includes: list[str]
    file_size_bytes: int | None = None
    download_url: str | None = None
    expires_at: datetime | None = None
    error_message: str | None = None
    created_at: datetime
    completed_at: datetime | None = None


class AccountDeletionCreateRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)
    confirmation: str = Field(default="XOA TAI KHOAN", min_length=4, max_length=40)
    reason: str | None = Field(default=None, max_length=500)
    execute_immediately: bool = False


class AccountDeactivateRequest(BaseModel):
    password: str | None = Field(default=None, max_length=128)


class AccountReactivateRequest(BaseModel):
    email_or_username: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    mfa_code: str | None = Field(default=None, max_length=16)


class DataDeletionJobOut(BaseModel):
    id: uuid.UUID
    subsystem: str
    status: str
    records_affected: int
    detail: str | None = None
    completed_at: datetime | None = None


class AccountDeletionStatusOut(BaseModel):
    id: uuid.UUID
    status: str
    reason: str | None = None
    grace_period_ends_at: datetime
    cancelled_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    jobs: list[DataDeletionJobOut] = Field(default_factory=list)


class RetentionPolicyOut(BaseModel):
    policy_key: str
    data_category: str
    purpose: str
    retention_days: int
    data_owner: str
    access_policy: str
    deletion_mechanism: str
    legal_hold_exempt: bool
    updated_at: datetime


class RetentionCleanupSummaryOut(BaseModel):
    expired_exports_cleaned: int
    expired_tokens_cleaned: int
    expired_email_changes_cleaned: int
    due_deletions_processed: int
    executed_at: datetime


class PrivacyAuditLogOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    target_id: str
    action: str
    outcome: str
    request_id: str | None = None
    ip_address: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class AIPrivacySummaryOut(BaseModel):
    allow_ai_memory: bool
    allow_personalized_feed: bool
    threads_count: int
    messages_count: int
    memories_count: int
    agent_tasks_count: int
