import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field


class DailyStatPointOut(BaseModel):
    stat_date: date
    views_count: int
    watch_time_seconds: int
    likes_count: int
    comments_count: int
    shares_count: int
    new_followers: int
    estimated_revenue_cents: int


class TopCreatorPostOut(BaseModel):
    id: uuid.UUID
    caption: str
    post_type: str
    is_sponsored: bool
    views_count: int
    likes_count: int
    comments_count: int
    shares_count: int


class CreatorAnalyticsSummaryOut(BaseModel):
    views: int
    watch_hours: float
    engagement_rate: float
    new_followers: int
    likes: int
    comments: int
    shares: int
    estimated_revenue_vnd: int


class CreatorAnalyticsOverviewOut(BaseModel):
    range: Literal["7d", "30d", "90d"]
    summary: CreatorAnalyticsSummaryOut
    daily_series: list[DailyStatPointOut]
    top_posts: list[TopCreatorPostOut]


class WalletOut(BaseModel):
    user_id: uuid.UUID
    currency: str
    available_balance: int
    pending_balance: int
    monetization_tier: str
    monetization_enabled: bool
    updated_at: datetime


class UpdateMonetizationRequest(BaseModel):
    monetization_enabled: bool


class WalletLedgerEntryOut(BaseModel):
    id: uuid.UUID
    entry_type: str
    amount: int
    balance_after: int
    reference_id: uuid.UUID | None = None
    counterparty_user_id: uuid.UUID | None = None
    note: str
    idempotency_key: str
    created_at: datetime


class TopupWalletRequest(BaseModel):
    amount: int = Field(ge=1000, le=100_000_000)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)
    provider: Literal["VNPAY_SANDBOX", "MOMO_SANDBOX", "STRIPE_SANDBOX"] = "VNPAY_SANDBOX"


class SendGiftRequest(BaseModel):
    creator_id: uuid.UUID
    amount: int = Field(ge=1000, le=50_000_000)
    post_id: uuid.UUID | None = None
    gift_name: str = Field(default="Kim cương VYRO", min_length=1, max_length=60)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)


class GiftReceiptOut(BaseModel):
    ledger_entry_id: uuid.UUID
    sender_balance_after: int
    creator_id: uuid.UUID
    amount: int
    gift_name: str
    idempotency_key: str


class SubscribeCreatorRequest(BaseModel):
    creator_id: uuid.UUID
    tier_name: str = Field(default="SUPPORTER", min_length=2, max_length=60)
    price_amount: int = Field(ge=10_000, le=10_000_000)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)


class SubscriptionOut(BaseModel):
    id: uuid.UUID
    subscriber_id: uuid.UUID
    creator_id: uuid.UUID
    tier_name: str
    price_amount: int
    status: str
    current_period_end: datetime
    created_at: datetime


class RequestPayoutInput(BaseModel):
    amount: int = Field(ge=10_000, le=100_000_000)
    destination_info: str = Field(min_length=5, max_length=255)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)


class PayoutRequestOut(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    amount: int
    destination_info: str
    status: str
    review_note: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class CommerceProductInput(BaseModel):
    title: str = Field(min_length=2, max_length=150)
    price_amount: int = Field(ge=1000, le=500_000_000)
    thumbnail_url: str | None = Field(default=None, max_length=500)
    external_or_shop_url: str = Field(min_length=8, max_length=500)


class CommerceProductOut(BaseModel):
    id: uuid.UUID
    seller_id: uuid.UUID
    title: str
    price_amount: int
    currency: str
    thumbnail_url: str | None = None
    external_or_shop_url: str
    status: str
    created_at: datetime


class TagPostProductInput(BaseModel):
    product_id: uuid.UUID
    timestamp_ms: int | None = Field(default=None, ge=0)
    pos_x: float | None = Field(default=None, ge=0.0, le=1.0)
    pos_y: float | None = Field(default=None, ge=0.0, le=1.0)


class PostProductTagOut(BaseModel):
    post_id: uuid.UUID
    product_id: uuid.UUID
    product_title: str
    price_amount: int
    external_or_shop_url: str
    timestamp_ms: int | None = None
    pos_x: float | None = None
    pos_y: float | None = None


class CreateCommerceOrderRequest(BaseModel):
    product_id: uuid.UUID
    quantity: int = Field(default=1, ge=1, le=50)
    post_id: uuid.UUID | None = None
    shipping_address: str = Field(default="Giao hàng tiêu chuẩn VYRO", min_length=3, max_length=300)
    idempotency_key: str | None = Field(default=None, min_length=4, max_length=120)


class CommerceOrderOut(BaseModel):
    id: uuid.UUID
    buyer_id: uuid.UUID
    seller_id: uuid.UUID
    product_id: uuid.UUID
    post_id: uuid.UUID | None = None
    affiliate_creator_id: uuid.UUID | None = None
    quantity: int
    unit_price: int
    total_amount: int
    affiliate_commission: int
    status: str
    shipping_address: str
    idempotency_key: str
    created_at: datetime
