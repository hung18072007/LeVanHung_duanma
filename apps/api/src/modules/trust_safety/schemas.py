import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ReportTargetType = Literal[
    "USER",
    "POST",
    "IMAGE",
    "VIDEO",
    "COMMENT",
    "MESSAGE",
    "CONVERSATION",
    "PROFILE",
    "LIVESTREAM",
]

ReportCategory = Literal[
    "SPAM",
    "HARASSMENT",
    "BULLYING",
    "HATE_SPEECH",
    "VIOLENCE",
    "THREATS",
    "SEXUAL_EXPLOITATION",
    "CHILD_SAFETY",
    "SCAM",
    "FRAUD",
    "IMPERSONATION",
    "COPYRIGHT",
    "MISINFORMATION",
    "SELF_HARM",
    "ILLEGAL_CONTENT",
    "OTHER",
]

ReportStatus = Literal[
    "PENDING",
    "UNDER_REVIEW",
    "NEEDS_MORE_INFORMATION",
    "ACTION_TAKEN",
    "DISMISSED",
    "APPEALED",
    "CLOSED",
]

PriorityLevel = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]

ModerationDecisionType = Literal[
    "ALLOW",
    "ALLOW_WITH_LIMITATION",
    "NEEDS_REVIEW",
    "REJECT",
    "REMOVE",
]

EnforcementLevelType = Literal[
    "WARNING",
    "VISIBILITY_RESTRICTION",
    "CONTENT_REMOVAL",
    "COMMENT_RESTRICTION",
    "MESSAGING_RESTRICTION",
    "TEMPORARY_SUSPENSION",
    "PERMANENT_SUSPENSION",
]


# ============================================================
# Phase 1: Block, Mute, Restrict
# ============================================================


class MuteUserRequest(BaseModel):
    mute_posts: bool = True
    mute_stories: bool = True
    mute_notifications: bool = True


class MuteUserOut(BaseModel):
    muted: bool
    user_id: uuid.UUID
    mute_posts: bool = True
    mute_stories: bool = True
    mute_notifications: bool = True


class MutedUserItemOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    is_verified: bool = False
    mute_posts: bool = True
    mute_stories: bool = True
    mute_notifications: bool = True
    created_at: datetime


class RestrictUserRequest(BaseModel):
    restrict_comments: bool = True
    restrict_messages: bool = True
    restrict_interactions: bool = True
    reason: str | None = Field(default=None, max_length=300)


class RestrictUserOut(BaseModel):
    restricted: bool
    user_id: uuid.UUID
    restrict_comments: bool = True
    restrict_messages: bool = True
    restrict_interactions: bool = True


class RestrictedUserItemOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    is_verified: bool = False
    restrict_comments: bool = True
    restrict_messages: bool = True
    restrict_interactions: bool = True
    reason: str | None = None
    created_at: datetime


class SafetyRelationshipOut(BaseModel):
    target_user_id: uuid.UUID
    is_blocked: bool = False
    is_blocked_by_target: bool = False
    is_muted: bool = False
    is_restricted: bool = False


# ============================================================
# Phase 2: Reporting System
# ============================================================


class CreateReportRequest(BaseModel):
    target_type: ReportTargetType
    target_id: uuid.UUID
    category: ReportCategory
    description: str | None = Field(default=None, max_length=1500)
    evidence_urls: list[str] = Field(default_factory=list, max_length=5)

    @field_validator("evidence_urls")
    @classmethod
    def validate_urls(cls, urls: list[str]) -> list[str]:
        cleaned: list[str] = []
        for u in urls:
            val = u.strip()
            if not val:
                continue
            if not (val.startswith("http://") or val.startswith("https://") or val.startswith("/")):
                raise ValueError("URL bằng chứng không hợp lệ.")
            cleaned.append(val[:500])
        return cleaned


class ReportItemOut(BaseModel):
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    category: str
    description: str | None = None
    status: str
    priority: str
    duplicate_count: int = 1
    resolution_decision: str | None = None
    resolution_note: str | None = None
    resolved_at: datetime | None = None
    created_at: datetime


class ReportEvidenceOut(BaseModel):
    id: uuid.UUID
    report_id: uuid.UUID
    evidence_type: str
    snapshot_json: dict[str, Any]
    signed_url: str
    retention_until: datetime | None = None
    created_at: datetime


class AdminReportDetailOut(BaseModel):
    id: uuid.UUID
    reporter_id: uuid.UUID | None = None
    reporter_username: str | None = None
    target_type: str
    target_id: uuid.UUID
    target_owner_id: uuid.UUID | None = None
    target_owner_username: str | None = None
    target_preview: str | None = None
    category: str
    description: str | None = None
    status: str
    priority: str
    assigned_moderator_id: uuid.UUID | None = None
    duplicate_of_report_id: uuid.UUID | None = None
    duplicate_count: int = 1
    internal_notes: str | None = None
    resolution_decision: str | None = None
    resolution_note: str | None = None
    evidence: list[ReportEvidenceOut] = Field(default_factory=list)
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class AssignReportRequest(BaseModel):
    moderator_id: uuid.UUID | None = None
    internal_note: str | None = Field(default=None, max_length=1000)


class ReportDecisionRequest(BaseModel):
    decision: Literal[
        "DISMISS",
        "NEEDS_MORE_INFORMATION",
        "WARN_USER",
        "LIMIT_VISIBILITY",
        "REMOVE_CONTENT",
        "RESTRICT_COMMENTS",
        "RESTRICT_MESSAGING",
        "SUSPEND_TEMPORARY",
        "SUSPEND_PERMANENT",
    ]
    note: str = Field(min_length=3, max_length=1000)
    internal_note: str | None = Field(default=None, max_length=1000)
    duration_days: int | None = Field(default=None, ge=1, le=365)


class ReportNoteRequest(BaseModel):
    internal_note: str = Field(min_length=1, max_length=1500)


# ============================================================
# Phase 3–5: Content Moderation Engine, AI Safety & Anti-Spam
# ============================================================


class ModerationAnalyzeRequest(BaseModel):
    target_type: str = Field(default="TEXT", max_length=20)
    target_id: uuid.UUID | None = None
    text: str | None = Field(default=None, max_length=5000)
    media_url: str | None = Field(default=None, max_length=500)
    use_ai: bool = True


class ModerationEvaluationOut(BaseModel):
    result_id: uuid.UUID
    task_id: uuid.UUID | None = None
    decision: ModerationDecisionType
    category: str
    confidence: float
    severity: PriorityLevel
    risk_score: float
    detection_source: str
    recommended_action: str
    provider_name: str | None = None
    model_version: str | None = None
    policy_version: str
    cost_usd: float = 0.0
    latency_ms: int = 0
    fallback_used: bool = False
    explanation: str | None = None
    signals: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class ModerationTaskOut(BaseModel):
    id: uuid.UUID
    target_type: str
    target_id: uuid.UUID
    target_owner_id: uuid.UUID | None = None
    report_id: uuid.UUID | None = None
    source: str
    status: str
    priority: str
    assigned_moderator_id: uuid.UUID | None = None
    risk_level: str
    risk_score: float
    internal_notes: str | None = None
    latest_result: ModerationEvaluationOut | None = None
    created_at: datetime
    completed_at: datetime | None = None


class ModerationReviewRequest(BaseModel):
    status: Literal["IN_REVIEW", "APPROVED", "REJECTED", "ESCALATED"]
    internal_note: str | None = Field(default=None, max_length=1000)
    review_label: Literal["CONFIRMED", "FALSE_POSITIVE", "FALSE_NEGATIVE"] | None = None


class ModerationActionRequest(BaseModel):
    action_type: Literal[
        "APPROVE",
        "LIMIT_VISIBILITY",
        "REMOVE_CONTENT",
        "WARN_USER",
        "RESTRICT_COMMENTS",
        "RESTRICT_MESSAGING",
        "SUSPEND_TEMP",
        "SUSPEND_PERM",
        "RESTORE",
        "DISMISS",
    ]
    reason: str = Field(min_length=3, max_length=1000)
    duration_days: int | None = Field(default=None, ge=1, le=365)


class CommunityPolicyOut(BaseModel):
    id: uuid.UUID
    policy_code: str
    version: str
    title: str
    category: str
    description: str
    severity_default: str
    is_active: bool


class SpamEventOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID | None = None
    event_type: str
    severity: str
    risk_score: float
    action_taken: str
    signals_json: dict[str, Any]
    created_at: datetime


# ============================================================
# Phase 6–8: Violations, Suspensions, Copyright, Appeals & Dashboard
# ============================================================


class UserViolationOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    enforcement_level: str
    target_type: str | None = None
    target_id: uuid.UUID | None = None
    reason: str
    evidence_ref: str | None = None
    starts_at: datetime
    ends_at: datetime | None = None
    status: str
    appeal_eligible: bool
    created_at: datetime


class CreateRestrictionViolationRequest(BaseModel):
    enforcement_level: Literal[
        "WARNING",
        "VISIBILITY_RESTRICTION",
        "COMMENT_RESTRICTION",
        "MESSAGING_RESTRICTION",
    ]
    reason: str = Field(min_length=3, max_length=1000)
    duration_hours: int | None = Field(default=72, ge=1, le=8760)
    policy_code: str | None = Field(default=None, max_length=60)
    target_type: str | None = None
    target_id: uuid.UUID | None = None


class CreateSuspensionRequest(BaseModel):
    suspension_type: Literal["TEMPORARY", "PERMANENT"] = "TEMPORARY"
    reason: str = Field(min_length=3, max_length=1000)
    duration_days: int | None = Field(default=7, ge=1, le=365)


class LiftSuspensionRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=500)


class UserSafetySummaryAdminOut(BaseModel):
    user_id: uuid.UUID
    username: str
    display_name: str
    status: str
    role: str
    suspended_until: datetime | None = None
    active_restrictions: list[str] = Field(default_factory=list)
    violations: list[UserViolationOut] = Field(default_factory=list)
    reports_against_count: int = 0
    appeals_count: int = 0


class AccountSafetyStatusOut(BaseModel):
    account_status: str
    suspended_until: datetime | None = None
    active_enforcements: list[UserViolationOut] = Field(default_factory=list)
    violation_history: list[UserViolationOut] = Field(default_factory=list)
    reports_submitted_count: int = 0
    appeals_count: int = 0


class CreateAppealRequest(BaseModel):
    violation_id: uuid.UUID | None = None
    report_id: uuid.UUID | None = None
    target_type: str = Field(default="VIOLATION", max_length=30)
    target_id: uuid.UUID | None = None
    reason_code: Literal[
        "FALSE_POSITIVE",
        "CONTEXT_MISUNDERSTOOD",
        "EDUCATIONAL_OR_NEWS",
        "AUTHORIZED_COPYRIGHT",
        "ACCOUNT_COMPROMISED",
        "OTHER",
    ]
    explanation: str = Field(min_length=10, max_length=2000)
    evidence_urls: list[str] = Field(default_factory=list, max_length=5)


class AppealReviewOut(BaseModel):
    id: uuid.UUID
    reviewer_id: uuid.UUID | None = None
    decision: str
    decision_note: str
    restored_target: bool
    restored_account: bool
    created_at: datetime


class AppealOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    violation_id: uuid.UUID | None = None
    report_id: uuid.UUID | None = None
    target_type: str
    target_id: uuid.UUID | None = None
    reason_code: str
    explanation: str
    evidence_urls_json: list[str] = Field(default_factory=list)
    status: str
    original_moderator_id: uuid.UUID | None = None
    reviews: list[AppealReviewOut] = Field(default_factory=list)
    resolved_at: datetime | None = None
    created_at: datetime


class AppealDecisionRequest(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    decision_note: str = Field(min_length=3, max_length=1000)
    restore_target: bool = True
    restore_account: bool = True


class CreateCopyrightComplaintRequest(BaseModel):
    target_type: Literal["POST", "IMAGE", "VIDEO", "AUDIO", "PROFILE"] = "POST"
    target_id: uuid.UUID | None = None
    content_url: str = Field(min_length=3, max_length=1000)
    work_title: str = Field(min_length=2, max_length=200)
    ownership_statement: str = Field(min_length=10, max_length=2000)
    evidence_details: str | None = Field(default=None, max_length=2000)


class CopyrightDecisionRequest(BaseModel):
    decision: Literal[
        "UNDER_REVIEW",
        "NEEDS_MORE_INFORMATION",
        "TAKEN_DOWN",
        "DISMISSED",
        "RESTORED",
    ]
    note: str = Field(min_length=3, max_length=1000)


class CopyrightComplaintOut(BaseModel):
    id: uuid.UUID
    claimant_id: uuid.UUID | None = None
    target_type: str
    target_id: uuid.UUID | None = None
    content_url: str
    work_title: str
    ownership_statement: str
    evidence_details: str | None = None
    status: str
    assigned_moderator_id: uuid.UUID | None = None
    resolution_note: str | None = None
    decision_history_json: list[dict[str, Any]] = Field(default_factory=list)
    resolved_at: datetime | None = None
    created_at: datetime


class ModerationAuditLogOut(BaseModel):
    id: uuid.UUID
    actor_id: uuid.UUID | None = None
    actor_role: str
    action: str
    target_type: str
    target_id: str
    diff_json: dict[str, Any]
    reason: str | None = None
    ip_address: str | None = None
    created_at: datetime


class AIMetricsOut(BaseModel):
    total_analyzed: int
    by_decision: dict[str, int]
    by_severity: dict[str, int]
    false_positive_count: int
    false_negative_count: int
    fallback_count: int
    total_cost_usd: float
    avg_latency_ms: float
    model_versions: list[str]
    policy_versions: list[str]


class ModerationDashboardOverviewOut(BaseModel):
    total_reports: int
    pending_reports: int
    under_review_reports: int
    high_priority_reports: int
    closed_reports: int
    removed_content_count: int
    restricted_accounts_count: int
    pending_appeals: int
    pending_copyright_complaints: int
    spam_events_24h: int
    pending_tasks: int
    ai_metrics: AIMetricsOut
