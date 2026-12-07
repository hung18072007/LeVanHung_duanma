import re
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

USERNAME_RE = re.compile(r"^[a-z0-9_.]{3,30}$")
RESERVED_USERNAMES = frozenset({"admin", "vyro", "support", "system", "moderator", "root", "api"})


def validate_password_strength(password: str) -> str:
    if len(password) < 8 or len(password) > 128:
        raise ValueError("Mật khẩu phải từ 8 đến 128 ký tự.")
    if not any(c.islower() for c in password):
        raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ thường.")
    if not any(c.isupper() for c in password):
        raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ hoa.")
    if not any(c.isdigit() for c in password):
        raise ValueError("Mật khẩu phải chứa ít nhất 1 chữ số.")
    return password


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    username: str = Field(min_length=3, max_length=30)
    display_name: str = Field(min_length=1, max_length=60)
    full_name: str | None = Field(default=None, max_length=100)
    password: str = Field(min_length=8, max_length=128)
    accepted_terms: bool = True

    @field_validator("email")
    @classmethod
    def check_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Địa chỉ email không hợp lệ.")
        return cleaned

    @field_validator("username")
    @classmethod
    def check_username(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if not USERNAME_RE.match(cleaned):
            raise ValueError("Username chỉ gồm chữ thường, số, '_' hoặc '.' (3-30 ký tự).")
        if cleaned in RESERVED_USERNAMES:
            raise ValueError("Username này thuộc hệ thống, vui lòng chọn tên khác.")
        return cleaned

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_strength(v)

    @field_validator("accepted_terms")
    @classmethod
    def check_terms(cls, v: bool) -> bool:
        if not v:
            raise ValueError("Bạn phải đồng ý với Điều khoản dịch vụ và Chính sách bảo mật.")
        return v


class RegisterResponse(BaseModel):
    user_id: uuid.UUID
    email: str
    username: str
    status: str
    verification_sent: bool
    dev_otp_preview: str | None = None


class VerifyEmailRequest(BaseModel):
    email: str
    token: str = Field(min_length=4, max_length=64)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ResendVerificationRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = True
    mfa_code: str | None = Field(default=None, max_length=16)


class RefreshRequest(BaseModel):
    refresh_token: str | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, v: str) -> str:
        return validate_password_strength(v)


class AuthSessionOut(BaseModel):
    id: uuid.UUID
    device_info: str | None = None
    device_label: str | None = None
    user_agent: str | None = None
    ip_address: str | None = None
    mfa_verified: bool = True
    created_at: datetime
    last_used_at: datetime | None = None
    expires_at: datetime
    is_current: bool = False
    is_active: bool = True


class SecurityOverviewOut(BaseModel):
    email: str
    email_verified: bool
    has_password: bool
    mfa_enabled: bool = False
    role: str
    permissions: list[str]
    active_sessions_count: int
    oauth_providers: list[str]
    last_login_at: datetime | None = None


class ForgotPasswordRequest(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.strip().lower()


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=4, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return validate_password_strength(v)


class GoogleOAuthUrlOut(BaseModel):
    auth_url: str
    state: str


class GoogleOAuthCallbackRequest(BaseModel):
    code: str
    state: str
    code_verifier: str


class UserSummaryOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    is_verified: bool = False
    role: str = "USER"


class AuthTokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str | None = None
    user: UserSummaryOut


class UserProfileOut(BaseModel):
    id: uuid.UUID
    username: str
    full_name: str | None = None
    display_name: str
    bio: str
    creator_category: str | None = None
    website_url: str | None
    avatar_url: str | None
    cover_url: str | None
    is_verified: bool
    is_private_account: bool
    followers_count: int
    following_count: int
    posts_count: int
    likes_received_count: int
    following_status: Literal["NONE", "PENDING", "ACCEPTED"] = "NONE"
    is_followed_by: bool = False
    is_blocked: bool = False
    is_muted: bool = False
    is_restricted: bool = False
    is_own_profile: bool = False


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, max_length=100)
    display_name: str | None = Field(default=None, min_length=1, max_length=60)
    bio: str | None = Field(default=None, max_length=160)
    creator_category: str | None = Field(default=None, max_length=50)
    website_url: str | None = Field(default=None, max_length=255)
    avatar_media_id: uuid.UUID | None = None
    cover_media_id: uuid.UUID | None = None

    @field_validator("website_url")
    @classmethod
    def check_url(cls, v: str | None) -> str | None:
        if v is None or v == "":
            return None
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("Liên kết phải bắt đầu bằng http:// hoặc https://")
        return v


AudienceScope = Literal["EVERYONE", "FOLLOWERS", "FOLLOWING", "MUTUAL", "NO_ONE", "NOBODY"]


class PrivacySettingsOut(BaseModel):
    is_private_account: bool
    who_can_comment: AudienceScope
    who_can_message: AudienceScope
    who_can_mention: AudienceScope = "EVERYONE"
    who_can_tag: AudienceScope = "EVERYONE"
    who_can_follow: Literal["EVERYONE", "NO_ONE", "NOBODY"] = "EVERYONE"
    who_can_add_to_group: AudienceScope = "EVERYONE"
    show_liked_posts: bool
    show_online_status: bool
    show_activity_status: bool = True
    show_followers_list: bool = True
    show_following_list: bool = True
    allow_profile_discovery: bool = True
    default_post_visibility: Literal["PUBLIC", "FOLLOWERS", "PRIVATE"] = "PUBLIC"
    allow_ai_memory: bool
    allow_personalized_feed: bool


class UpdatePrivacySettingsRequest(BaseModel):
    is_private_account: bool | None = None
    who_can_comment: AudienceScope | None = None
    who_can_message: AudienceScope | None = None
    who_can_mention: AudienceScope | None = None
    who_can_tag: AudienceScope | None = None
    who_can_follow: Literal["EVERYONE", "NO_ONE", "NOBODY"] | None = None
    who_can_add_to_group: AudienceScope | None = None
    show_liked_posts: bool | None = None
    show_online_status: bool | None = None
    show_activity_status: bool | None = None
    show_followers_list: bool | None = None
    show_following_list: bool | None = None
    allow_profile_discovery: bool | None = None
    default_post_visibility: Literal["PUBLIC", "FOLLOWERS", "PRIVATE"] | None = None
    allow_ai_memory: bool | None = None
    allow_personalized_feed: bool | None = None


class FollowActionOut(BaseModel):
    following_status: Literal["NONE", "PENDING", "ACCEPTED"]
    followers_count: int


class FollowStatusOut(BaseModel):
    following_status: Literal["NONE", "PENDING", "ACCEPTED"]
    is_followed_by: bool
    followers_count: int
    following_count: int


class FollowRequestItemOut(BaseModel):
    follower: UserSummaryOut
    created_at: datetime


class ReportUserRequest(BaseModel):
    reason_code: Literal[
        "SPAM",
        "HARASSMENT",
        "BULLYING",
        "HATE_SPEECH",
        "NSFW",
        "SEXUAL_EXPLOITATION",
        "CHILD_SAFETY",
        "VIOLENCE",
        "THREATS",
        "SCAM",
        "FRAUD",
        "IMPERSONATION",
        "COPYRIGHT",
        "MISINFORMATION",
        "SELF_HARM",
        "ILLEGAL_CONTENT",
        "OTHER",
    ]
    description: str | None = Field(default=None, max_length=1500)


class DeleteAccountRequest(BaseModel):
    password: str | None = None
    reason: str | None = Field(default=None, max_length=500)
