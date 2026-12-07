import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from modules.social_feed.schemas import HashtagOut, PostOut


class SearchUserItemOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    full_name: str | None = None
    bio: str = ""
    creator_category: str | None = None
    avatar_url: str | None = None
    is_verified: bool = False
    followers_count: int = 0
    mutual_followers_count: int = 0
    following_status: Literal["NONE", "PENDING", "ACCEPTED"] = "NONE"
    relevance_score: float = 0.0


class SearchCommentItemOut(BaseModel):
    id: uuid.UUID
    post_id: uuid.UUID
    content: str
    likes_count: int = 0
    author_username: str
    author_display_name: str
    author_avatar_url: str | None = None
    created_at: datetime


class GlobalSearchResponseOut(BaseModel):
    query: str
    normalized_query: str
    search_type: str
    sort: str
    took_ms: int = 0
    users: list[SearchUserItemOut] = Field(default_factory=list)
    posts: list[PostOut] = Field(default_factory=list)
    videos: list[PostOut] = Field(default_factory=list)
    images: list[PostOut] = Field(default_factory=list)
    hashtags: list[HashtagOut] = Field(default_factory=list)
    comments: list[SearchCommentItemOut] = Field(default_factory=list)
    next_cursor: str | None = None
    has_more: bool = False


class AutocompleteUserSuggestionOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    avatar_url: str | None = None
    is_verified: bool = False


class AutocompleteHashtagSuggestionOut(BaseModel):
    tag: str
    display_tag: str
    posts_count: int = 0


class SearchSuggestionsOut(BaseModel):
    query: str
    users: list[AutocompleteUserSuggestionOut] = Field(default_factory=list)
    hashtags: list[AutocompleteHashtagSuggestionOut] = Field(default_factory=list)
    recent_history: list[str] = Field(default_factory=list)
    popular_queries: list[str] = Field(default_factory=list)


class SearchHistoryItemOut(BaseModel):
    id: uuid.UUID
    query_text: str
    search_type: str
    result_count: int
    created_at: datetime


class SearchClickTrackRequest(BaseModel):
    query: str = Field(min_length=1, max_length=120)
    target_type: Literal["USER", "POST", "VIDEO", "IMAGE", "HASHTAG", "COMMENT"]
    target_id: uuid.UUID
    position: int = Field(default=0, ge=0, le=200)
    from_autocomplete: bool = False


class HashtagDetailOut(BaseModel):
    id: uuid.UUID
    tag: str
    display_tag: str
    posts_count: int
    trend_score: float
    is_trending: bool = False
    is_following: bool = False
    related_hashtags: list[HashtagOut] = Field(default_factory=list)


class TrendingTopicOut(BaseModel):
    topic: str
    posts_count: int
    engagement_sum: float
    is_trending: bool = False


class TrendingCreatorOut(BaseModel):
    id: uuid.UUID
    username: str
    display_name: str
    creator_category: str | None = None
    avatar_url: str | None = None
    is_verified: bool = False
    followers_count: int = 0
    recent_engagement: float = 0.0
    following_status: Literal["NONE", "PENDING", "ACCEPTED"] = "NONE"


class TrendingBundleOut(BaseModel):
    window: Literal["1h", "6h", "24h", "7d"] = "24h"
    has_sufficient_data: bool = False
    label: str = "Phổ biến & Mới nhất"
    videos: list[PostOut] = Field(default_factory=list)
    posts: list[PostOut] = Field(default_factory=list)
    hashtags: list[HashtagOut] = Field(default_factory=list)
    creators: list[TrendingCreatorOut] = Field(default_factory=list)
    topics: list[TrendingTopicOut] = Field(default_factory=list)


class ExploreFeedOut(BaseModel):
    trending_videos: list[PostOut] = Field(default_factory=list)
    trending_hashtags: list[HashtagOut] = Field(default_factory=list)
    popular_creators: list[TrendingCreatorOut] = Field(default_factory=list)
    recommended_videos: list[PostOut] = Field(default_factory=list)
    recommended_posts: list[PostOut] = Field(default_factory=list)
    suggested_accounts: list[TrendingCreatorOut] = Field(default_factory=list)
    topics_for_you: list[TrendingTopicOut] = Field(default_factory=list)
    recently_popular: list[PostOut] = Field(default_factory=list)
    next_cursor: str | None = None
    has_more: bool = False


class UserInterestsOut(BaseModel):
    preferred_topics: list[str] = Field(default_factory=list)
    hidden_topics: list[str] = Field(default_factory=list)
    hidden_post_ids: list[str] = Field(default_factory=list)
    hidden_creator_ids: list[str] = Field(default_factory=list)
    language_preference: str = "vi"


class UpdateUserInterestsRequest(BaseModel):
    preferred_topics: list[str] | None = Field(default=None, max_length=25)
    hidden_topics: list[str] | None = Field(default=None, max_length=50)
    language_preference: str | None = Field(default=None, max_length=15)
    reset: bool = False


class RecommendationFeedbackRequest(BaseModel):
    feedback_type: Literal["NOT_INTERESTED", "HIDE", "HIDE_TOPIC", "MORE_LIKE_THIS"]
    topic: str | None = Field(default=None, max_length=100)
    reason: str | None = Field(default=None, max_length=250)


class SearchAnalyticsSummaryOut(BaseModel):
    total_searches: int
    unique_queries: int
    total_clicks: int
    click_through_rate: float
    zero_result_queries: list[dict[str, Any]] = Field(default_factory=list)
    popular_queries: list[dict[str, Any]] = Field(default_factory=list)
    avg_latency_ms: float = 0.0
    trending_snapshots_count: int = 0
