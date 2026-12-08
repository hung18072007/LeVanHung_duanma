import uuid
from datetime import UTC, date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from core_shared.database import Base, generate_uuid7


class CreatorDailyStat(Base):
    """Bảng tổng hợp chỉ số Creator theo ngày (tránh scan bảng watch_events)."""

    __tablename__ = "creator_daily_stats"

    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    stat_date: Mapped[date] = mapped_column(Date, primary_key=True)
    views_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    impressions_count: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, server_default="0"
    )
    unique_viewers: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    rewatches_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    watch_time_seconds: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    avg_watch_duration_ms: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    completion_rate: Mapped[float] = mapped_column(
        Float, nullable=False, default=0.0, server_default="0"
    )
    likes_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    comments_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    shares_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    saves_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    new_followers: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    followers_lost: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    net_follower_growth: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    profile_visits: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    published_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    returning_viewers: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    estimated_revenue_cents: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class CreatorWallet(Base):
    """Ví Creator lưu số dư bằng BIGINT (VND) để đảm bảo chính xác tuyệt đối."""

    __tablename__ = "creator_wallets"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    available_balance: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    pending_balance: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    monetization_tier: Mapped[str] = mapped_column(String(30), nullable=False, default="STARTER")
    monetization_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )


class WalletLedgerEntry(Base):
    """Sổ cái giao dịch bất biến (Append-only) chống ghi trùng qua idempotency_key."""

    __tablename__ = "wallet_ledger_entries"
    __table_args__ = (Index("idx_wallet_ledger_user_time", "wallet_user_id", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    wallet_user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("creator_wallets.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    entry_type: Mapped[str] = mapped_column(String(30), nullable=False)
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    balance_after: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reference_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    counterparty_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    note: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class CreatorSubscription(Base):
    """Gói đăng ký hội viên trả phí của người hâm mộ với Creator."""

    __tablename__ = "creator_subscriptions"
    __table_args__ = (
        Index("idx_creator_subs_creator", "creator_id", "status"),
        Index("idx_creator_subs_subscriber", "subscriber_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    subscriber_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    creator_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    tier_name: Mapped[str] = mapped_column(String(60), nullable=False, default="SUPPORTER")
    price_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    current_period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class PayoutRequest(Base):
    """Yêu cầu rút tiền từ ví Creator để Admin xét duyệt."""

    __tablename__ = "payout_requests"
    __table_args__ = (Index("idx_payouts_status_time", "status", "created_at"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("creator_wallets.user_id", ondelete="RESTRICT"),
        nullable=False,
    )
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    destination_info: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PENDING")
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(String(300), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class CommerceProduct(Base):
    """Social Commerce Hook: Danh mục sản phẩm của Creator/Merchant."""

    __tablename__ = "commerce_products"
    __table_args__ = (Index("idx_commerce_seller_status", "seller_id", "status"),)

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    price_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="VND")
    thumbnail_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_or_shop_url: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )


class PostProductTag(Base):
    """Social Commerce Hook: Gắn thẻ sản phẩm lên bài viết/video ngắn."""

    __tablename__ = "post_product_tags"

    post_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("commerce_products.id", ondelete="CASCADE"), primary_key=True
    )
    timestamp_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pos_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    pos_y: Mapped[float | None] = mapped_column(Float, nullable=True)


class CommerceOrder(Base):
    """Đơn hàng Social Commerce thanh toán qua Ví VYRO & chia hoa hồng Affiliate."""

    __tablename__ = "commerce_orders"
    __table_args__ = (
        Index("idx_commerce_orders_buyer", "buyer_id", "created_at"),
        Index("idx_commerce_orders_seller", "seller_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=generate_uuid7
    )
    buyer_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    seller_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    product_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("commerce_products.id", ondelete="RESTRICT"), nullable=False
    )
    post_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    affiliate_creator_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), nullable=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    unit_price: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_amount: Mapped[int] = mapped_column(BigInteger, nullable=False)
    affiliate_commission: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="PAID")
    shipping_address: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(UTC)
    )
