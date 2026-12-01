import uuid
from datetime import datetime

from pydantic import BaseModel

from modules.social_feed.schemas import PostOut


class RecommendedPostItemOut(BaseModel):
    post: PostOut
    relevance_score: float
    match_reason: str


class RecommendationFeedOut(BaseModel):
    personalized: bool
    signal_count: int
    items: list[RecommendedPostItemOut]


class RebuildProfileOut(BaseModel):
    user_id: uuid.UUID
    signal_count: int
    preferred_types: dict[str, float]
    updated_at: datetime
