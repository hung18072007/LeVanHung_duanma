import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class PostMediaInput(BaseModel):
    media_id: uuid.UUID
    sort_order: int = Field(ge=0, le=9, default=0)
    alt_text: str | None = Field(default=None, max_length=300)


class CreatePostRequest(BaseModel):
    post_type: Literal["VIDEO", "IMAGE", "TEXT", "MIXED"]
    caption: str = Field(default="", max_length=2200)
    visibility: Literal["PUBLIC", "FOLLOWERS", "PRIVATE"] = "PUBLIC"
    status: Literal["PUBLISHED", "DRAFT"] = "PUBLISHED"
    allow_comments: bool = True
    is_sponsored: bool = False
    hashtags: list[str] = Field(default_factory=list, max_length=20)
    media_items: list[PostMediaInput] = Field(default_factory=list, max_length=10)


class UpdatePostRequest(BaseModel):
    caption: str | None = Field(default=None, max_length=2200)
    visibility: Literal["PUBLIC", "FOLLOWERS", "PRIVATE"] | None = None
    status: Literal["PUBLISHED", "DRAFT", "HIDDEN"] | None = None
    allow_comments: bool | None = None
    hashtags: list[str] | None = Field(default=None, max_length=20)
    media_items: list[PostMediaInput] | None = Field(default=None, max_length=10)


class PostAuthorOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    is_verified: bool = False


class PostMediaOut(BaseModel):
    media_id: uuid.UUID
    media_kind: str
    sort_order: int
    alt_text: str | None = None
    hls_manifest_url: str | None = None
    mp4_fallback_url: str | None = None
    public_url: str | None = None
    thumbnail_url: str | None = None
    width: int | None = None
    height: int | None = None
    duration_ms: int | None = None


class PostOut(BaseModel):
    id: uuid.UUID
    post_type: str
    caption: str
    visibility: str
    status: str = "PUBLISHED"
    allow_comments: bool
    is_sponsored: bool = False
    views_count: int
    likes_count: int
    comments_count: int
    shares_count: int
    bookmarks_count: int
    published_at: datetime
    updated_at: datetime | None = None
    author: PostAuthorOut
    media: list[PostMediaOut]
    hashtags: list[str]
    is_liked: bool = False
    is_bookmarked: bool = False
    is_following_author: bool = False


class InteractionCountOut(BaseModel):
    active: bool
    count: int


class CreateCommentRequest(BaseModel):
    content: str = Field(min_length=1, max_length=1000)
    parent_comment_id: uuid.UUID | None = None


class UpdateCommentRequest(BaseModel):
    content: str = Field(min_length=1, max_length=1000)


class CommentOut(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    parent_comment_id: uuid.UUID | None = None
    reply_to_user_id: uuid.UUID | None = None
    content: str
    likes_count: int
    replies_count: int
    is_pinned: bool
    is_liked: bool = False
    created_at: datetime
    updated_at: datetime | None = None
    author: PostAuthorOut


class SharePostRequest(BaseModel):
    share_type: Literal["INTERNAL", "LINK", "REPOST"] = "LINK"
    message: str | None = Field(default=None, max_length=500)


class ShareLinkOut(BaseModel):
    post_id: uuid.UUID
    share_url: str
    shares_count: int


class PostViewRequest(BaseModel):
    watch_duration_ms: int = Field(default=0, ge=0)
    source_feed: Literal["FOR_YOU", "FOLLOWING", "PROFILE", "SEARCH", "SHARE", "EXPLORE"] = (
        "FOR_YOU"
    )
    session_anon_id: str | None = Field(default=None, max_length=64)


class PostViewOut(BaseModel):
    counted: bool
    views_count: int


class WatchEventItem(BaseModel):
    post_id: uuid.UUID
    watch_duration_ms: int = Field(ge=0)
    video_duration_ms: int | None = Field(default=None, ge=0)
    source_feed: Literal["FOR_YOU", "FOLLOWING", "PROFILE", "SEARCH", "SHARE", "EXPLORE"] = (
        "FOR_YOU"
    )


class WatchEventsBatchRequest(BaseModel):
    events: list[WatchEventItem] = Field(min_length=1, max_length=50)
    session_anon_id: str | None = Field(default=None, max_length=64)


class WatchHistoryItemOut(BaseModel):
    id: uuid.UUID
    watched_at: datetime
    watch_duration_ms: int
    completion_rate: float
    post: PostOut


class HashtagOut(BaseModel):
    tag: str
    display_tag: str
    posts_count: int
    trend_score: float


class SearchResultOut(BaseModel):
    users: list[PostAuthorOut]
    posts: list[PostOut]
    hashtags: list[HashtagOut]


class ReportContentRequest(BaseModel):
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
