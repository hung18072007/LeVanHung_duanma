import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import generate_uuid7
from core_shared.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationAppError,
)
from modules.creator_economy.models import (
    CommerceOrder,
    CommerceProduct,
    CreatorDailyStat,
    CreatorSubscription,
    CreatorWallet,
    PayoutRequest,
    PostProductTag,
    WalletLedgerEntry,
)
from modules.creator_economy.schemas import (
    CommerceOrderOut,
    CommerceProductInput,
    CommerceProductOut,
    CreateCommerceOrderRequest,
    CreatorAnalyticsOverviewOut,
    CreatorAnalyticsSummaryOut,
    DailyStatPointOut,
    GiftReceiptOut,
    PayoutRequestOut,
    PostProductTagOut,
    RequestPayoutInput,
    SendGiftRequest,
    SubscribeCreatorRequest,
    SubscriptionOut,
    TagPostProductInput,
    TopCreatorPostOut,
    TopupWalletRequest,
    WalletLedgerEntryOut,
    WalletOut,
)
from modules.social_feed.facade import SocialFeedFacade
from modules.users_auth.facade import UsersFacade


class CreatorEconomyService:
    """Kinh tế sáng tạo: Rollup thống kê Creator, Ví & Sổ cái bất biến, Quà tặng & Commerce."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._users = UsersFacade(session)
        self._feed = SocialFeedFacade(session)

    async def _get_or_create_wallet(
        self, user_id: uuid.UUID, *, for_update: bool = False
    ) -> CreatorWallet:
        stmt = select(CreatorWallet).where(CreatorWallet.user_id == user_id)
        if for_update:
            stmt = stmt.with_for_update()
        wallet = (await self._session.execute(stmt)).scalar_one_or_none()
        if wallet is not None:
            return wallet

        try:
            async with self._session.begin_nested():
                wallet = CreatorWallet(user_id=user_id, currency="VND")
                self._session.add(wallet)
                await self._session.flush()
        except IntegrityError:
            pass

        stmt = select(CreatorWallet).where(CreatorWallet.user_id == user_id)
        if for_update:
            stmt = stmt.with_for_update()
        found = (await self._session.execute(stmt)).scalar_one()
        return found

    @staticmethod
    def _to_wallet_out(wallet: CreatorWallet) -> WalletOut:
        return WalletOut(
            user_id=wallet.user_id,
            currency=wallet.currency,
            available_balance=int(wallet.available_balance),
            pending_balance=int(wallet.pending_balance),
            monetization_tier=wallet.monetization_tier,
            monetization_enabled=bool(wallet.monetization_enabled),
            updated_at=wallet.updated_at,
        )

    @staticmethod
    def _to_ledger_out(row: WalletLedgerEntry) -> WalletLedgerEntryOut:
        return WalletLedgerEntryOut(
            id=row.id,
            entry_type=row.entry_type,
            amount=int(row.amount),
            balance_after=int(row.balance_after),
            reference_id=row.reference_id,
            counterparty_user_id=row.counterparty_user_id,
            note=row.note,
            idempotency_key=row.idempotency_key,
            created_at=row.created_at,
        )

    @staticmethod
    def _to_payout_out(row: PayoutRequest) -> PayoutRequestOut:
        return PayoutRequestOut(
            id=row.id,
            user_id=row.user_id,
            amount=int(row.amount),
            destination_info=row.destination_info,
            status=row.status,
            review_note=row.review_note,
            created_at=row.created_at,
            reviewed_at=row.reviewed_at,
        )

    @staticmethod
    def _to_product_out(row: CommerceProduct) -> CommerceProductOut:
        return CommerceProductOut(
            id=row.id,
            seller_id=row.seller_id,
            title=row.title,
            price_amount=int(row.price_amount),
            currency=row.currency,
            thumbnail_url=row.thumbnail_url,
            external_or_shop_url=row.external_or_shop_url,
            status=row.status,
            created_at=row.created_at,
        )

    async def rollup_creator_daily_stats(self, creator_id: uuid.UUID, *, days: int = 30) -> int:
        now = datetime.now(UTC)
        since_dt = (now - timedelta(days=days - 1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )

        activity_by_day = await self._feed.get_creator_daily_rollup(creator_id, since_dt)
        followers_by_day = await self._users.get_daily_new_followers(creator_id, since_dt)

        ledger_rows = (
            (
                await self._session.execute(
                    select(WalletLedgerEntry).where(
                        WalletLedgerEntry.wallet_user_id == creator_id,
                        WalletLedgerEntry.entry_type.in_(
                            ("GIFT_IN", "SUBSCRIPTION_IN", "AD_SHARE")
                        ),
                        WalletLedgerEntry.created_at >= since_dt,
                    )
                )
            )
            .scalars()
            .all()
        )
        revenue_by_day: dict[date, int] = {}
        for entry in ledger_rows:
            ts = (
                entry.created_at.replace(tzinfo=UTC)
                if entry.created_at.tzinfo is None
                else entry.created_at.astimezone(UTC)
            )
            d = ts.date()
            revenue_by_day[d] = revenue_by_day.get(d, 0) + max(0, int(entry.amount))

        all_dates = (
            set(activity_by_day.keys()) | set(followers_by_day.keys()) | set(revenue_by_day.keys())
        )
        all_dates.add(now.date())

        for stat_date in all_dates:
            act = activity_by_day.get(stat_date)
            views = act.valid_views if act else 0
            watch_secs = act.watch_time_seconds if act else 0
            likes = act.likes_count if act else 0
            comments = act.comments_count if act else 0
            shares = act.shares_count if act else 0
            new_followers = followers_by_day.get(stat_date, 0)
            # Doanh thu thực nhận từ quà tặng/hội viên + ước tính RPM 10 VND/view hợp lệ
            revenue = revenue_by_day.get(stat_date, 0) + (views * 10)

            existing = (
                await self._session.execute(
                    select(CreatorDailyStat).where(
                        CreatorDailyStat.creator_id == creator_id,
                        CreatorDailyStat.stat_date == stat_date,
                    )
                )
            ).scalar_one_or_none()
            if existing is None:
                self._session.add(
                    CreatorDailyStat(
                        creator_id=creator_id,
                        stat_date=stat_date,
                        views_count=views,
                        watch_time_seconds=watch_secs,
                        likes_count=likes,
                        comments_count=comments,
                        shares_count=shares,
                        new_followers=new_followers,
                        estimated_revenue_cents=revenue,
                    )
                )
            else:
                existing.views_count = views
                existing.watch_time_seconds = watch_secs
                existing.likes_count = likes
                existing.comments_count = comments
                existing.shares_count = shares
                existing.new_followers = new_followers
                existing.estimated_revenue_cents = revenue

        await self._session.commit()
        return len(all_dates)

    async def get_analytics_overview(
        self, creator_id: uuid.UUID, range_key: Literal["7d", "30d", "90d"] = "30d"
    ) -> CreatorAnalyticsOverviewOut:
        days_map = {"7d": 7, "30d": 30, "90d": 90}
        days = days_map[range_key]
        await self.rollup_creator_daily_stats(creator_id, days=days)

        start_date = (datetime.now(UTC) - timedelta(days=days - 1)).date()
        rows = (
            (
                await self._session.execute(
                    select(CreatorDailyStat)
                    .where(
                        CreatorDailyStat.creator_id == creator_id,
                        CreatorDailyStat.stat_date >= start_date,
                    )
                    .order_by(CreatorDailyStat.stat_date.asc())
                )
            )
            .scalars()
            .all()
        )

        total_views = sum(int(r.views_count) for r in rows)
        total_watch_secs = sum(int(r.watch_time_seconds) for r in rows)
        total_likes = sum(int(r.likes_count) for r in rows)
        total_comments = sum(int(r.comments_count) for r in rows)
        total_shares = sum(int(r.shares_count) for r in rows)
        total_followers = sum(int(r.new_followers) for r in rows)
        total_rev = sum(int(r.estimated_revenue_cents) for r in rows)
        eng_rate = (
            round((total_likes + total_comments + total_shares) / total_views, 4)
            if total_views > 0
            else 0.0
        )

        top_posts = await self._feed.get_top_creator_posts(creator_id, limit=5)

        return CreatorAnalyticsOverviewOut(
            range=range_key,
            summary=CreatorAnalyticsSummaryOut(
                views=total_views,
                watch_hours=round(total_watch_secs / 3600.0, 2),
                engagement_rate=eng_rate,
                new_followers=total_followers,
                likes=total_likes,
                comments=total_comments,
                shares=total_shares,
                estimated_revenue_vnd=total_rev,
            ),
            daily_series=[
                DailyStatPointOut(
                    stat_date=r.stat_date,
                    views_count=int(r.views_count),
                    watch_time_seconds=int(r.watch_time_seconds),
                    likes_count=int(r.likes_count),
                    comments_count=int(r.comments_count),
                    shares_count=int(r.shares_count),
                    new_followers=int(r.new_followers),
                    estimated_revenue_cents=int(r.estimated_revenue_cents),
                )
                for r in rows
            ],
            top_posts=[
                TopCreatorPostOut(
                    id=p.id,
                    caption=p.caption,
                    post_type=p.post_type,
                    is_sponsored=p.is_sponsored,
                    views_count=p.views_count,
                    likes_count=p.likes_count,
                    comments_count=p.comments_count,
                    shares_count=p.shares_count,
                )
                for p in top_posts
            ],
        )

    async def get_wallet(self, user_id: uuid.UUID) -> WalletOut:
        wallet = await self._get_or_create_wallet(user_id)
        await self._session.commit()
        return self._to_wallet_out(wallet)

    async def update_monetization(self, user_id: uuid.UUID, enabled: bool) -> WalletOut:
        wallet = await self._get_or_create_wallet(user_id, for_update=True)
        wallet.monetization_enabled = enabled
        if enabled and wallet.monetization_tier == "STARTER":
            wallet.monetization_tier = "CREATOR_PARTNER"
        await self._session.commit()
        return self._to_wallet_out(wallet)

    async def list_ledger(self, user_id: uuid.UUID, limit: int = 50) -> list[WalletLedgerEntryOut]:
        await self._get_or_create_wallet(user_id)
        rows = (
            (
                await self._session.execute(
                    select(WalletLedgerEntry)
                    .where(WalletLedgerEntry.wallet_user_id == user_id)
                    .order_by(WalletLedgerEntry.created_at.desc())
                    .limit(limit)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_ledger_out(r) for r in rows]

    async def topup_wallet(
        self, user_id: uuid.UUID, payload: TopupWalletRequest, idempotency_key: str
    ) -> WalletLedgerEntryOut:
        existing = (
            await self._session.execute(
                select(WalletLedgerEntry).where(
                    WalletLedgerEntry.idempotency_key == idempotency_key
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.wallet_user_id != user_id:
                raise ConflictError(
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    message="Idempotency-Key đã được sử dụng cho tài khoản khác.",
                )
            return self._to_ledger_out(existing)

        await self._get_or_create_wallet(user_id, for_update=True)
        await self._session.execute(
            update(CreatorWallet)
            .where(CreatorWallet.user_id == user_id)
            .values(available_balance=CreatorWallet.available_balance + payload.amount)
        )
        refreshed = (
            await self._session.execute(
                select(CreatorWallet).where(CreatorWallet.user_id == user_id)
            )
        ).scalar_one()

        entry = WalletLedgerEntry(
            id=generate_uuid7(),
            wallet_user_id=user_id,
            entry_type="TOPUP_IN",
            amount=payload.amount,
            balance_after=int(refreshed.available_balance),
            note=f"Nạp ví qua cổng {payload.provider}",
            idempotency_key=idempotency_key,
        )
        self._session.add(entry)
        await self._session.commit()
        return self._to_ledger_out(entry)

    async def _transfer_between_wallets(
        self,
        *,
        sender_id: uuid.UUID,
        recipient_id: uuid.UUID,
        amount: int,
        debit_type: str,
        credit_type: str,
        reference_id: uuid.UUID | None,
        note_sender: str,
        note_recipient: str,
        idempotency_key: str,
    ) -> tuple[WalletLedgerEntry, WalletLedgerEntry]:
        if sender_id == recipient_id:
            raise ValidationAppError(
                code="SELF_TRANSFER_FORBIDDEN",
                message="Không thể tự gửi giao dịch cho chính mình.",
            )
        if not await self._users.user_exists(recipient_id):
            raise NotFoundError(
                code="CREATOR_NOT_FOUND", message="Không tìm thấy Creator nhận giao dịch."
            )

        debit_key = f"{idempotency_key}:debit"
        credit_key = f"{idempotency_key}:credit"
        existing_debit = (
            await self._session.execute(
                select(WalletLedgerEntry).where(WalletLedgerEntry.idempotency_key == debit_key)
            )
        ).scalar_one_or_none()
        if existing_debit is not None:
            if existing_debit.wallet_user_id != sender_id:
                raise ConflictError(
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    message="Idempotency-Key đã thuộc giao dịch khác.",
                )
            existing_credit = (
                await self._session.execute(
                    select(WalletLedgerEntry).where(WalletLedgerEntry.idempotency_key == credit_key)
                )
            ).scalar_one()
            return existing_debit, existing_credit

        # Khóa theo thứ tự UUID cố định để chống deadlock khi hai user gửi qua lại đồng thời.
        for uid in sorted([sender_id, recipient_id], key=str):
            await self._get_or_create_wallet(uid, for_update=True)

        res = await self._session.execute(
            update(CreatorWallet)
            .where(
                CreatorWallet.user_id == sender_id,
                CreatorWallet.available_balance >= amount,
            )
            .values(available_balance=CreatorWallet.available_balance - amount)
        )
        if int(getattr(res, "rowcount", 0) or 0) != 1:
            await self._session.rollback()
            raise ValidationAppError(
                code="INSUFFICIENT_BALANCE",
                message="Số dư khả dụng trong ví không đủ để thực hiện giao dịch.",
            )

        await self._session.execute(
            update(CreatorWallet)
            .where(CreatorWallet.user_id == recipient_id)
            .values(available_balance=CreatorWallet.available_balance + amount)
        )

        sender_wallet = (
            await self._session.execute(
                select(CreatorWallet).where(CreatorWallet.user_id == sender_id)
            )
        ).scalar_one()
        recipient_wallet = (
            await self._session.execute(
                select(CreatorWallet).where(CreatorWallet.user_id == recipient_id)
            )
        ).scalar_one()

        debit_entry = WalletLedgerEntry(
            id=generate_uuid7(),
            wallet_user_id=sender_id,
            entry_type=debit_type,
            amount=-amount,
            balance_after=int(sender_wallet.available_balance),
            reference_id=reference_id,
            counterparty_user_id=recipient_id,
            note=note_sender,
            idempotency_key=debit_key,
        )
        credit_entry = WalletLedgerEntry(
            id=generate_uuid7(),
            wallet_user_id=recipient_id,
            entry_type=credit_type,
            amount=amount,
            balance_after=int(recipient_wallet.available_balance),
            reference_id=reference_id,
            counterparty_user_id=sender_id,
            note=note_recipient,
            idempotency_key=credit_key,
        )
        self._session.add(debit_entry)
        self._session.add(credit_entry)
        return debit_entry, credit_entry

    async def send_gift(
        self, sender_id: uuid.UUID, payload: SendGiftRequest, idempotency_key: str
    ) -> GiftReceiptOut:
        debit_entry, _ = await self._transfer_between_wallets(
            sender_id=sender_id,
            recipient_id=payload.creator_id,
            amount=payload.amount,
            debit_type="GIFT_OUT",
            credit_type="GIFT_IN",
            reference_id=payload.post_id,
            note_sender=f"Tặng {payload.gift_name} cho Creator",
            note_recipient=f"Nhận {payload.gift_name} từ người hâm mộ",
            idempotency_key=idempotency_key,
        )
        await self._session.commit()
        return GiftReceiptOut(
            ledger_entry_id=debit_entry.id,
            sender_balance_after=int(debit_entry.balance_after),
            creator_id=payload.creator_id,
            amount=payload.amount,
            gift_name=payload.gift_name,
            idempotency_key=idempotency_key,
        )

    async def subscribe_creator(
        self, subscriber_id: uuid.UUID, payload: SubscribeCreatorRequest, idempotency_key: str
    ) -> SubscriptionOut:
        sub_id = generate_uuid7()
        debit_entry, _ = await self._transfer_between_wallets(
            sender_id=subscriber_id,
            recipient_id=payload.creator_id,
            amount=payload.price_amount,
            debit_type="SUBSCRIPTION_OUT",
            credit_type="SUBSCRIPTION_IN",
            reference_id=sub_id,
            note_sender=f"Đăng ký hội viên {payload.tier_name}",
            note_recipient=f"Doanh thu hội viên {payload.tier_name}",
            idempotency_key=idempotency_key,
        )
        if debit_entry.reference_id is not None and debit_entry.reference_id != sub_id:
            existing_sub = (
                await self._session.execute(
                    select(CreatorSubscription).where(
                        CreatorSubscription.id == debit_entry.reference_id
                    )
                )
            ).scalar_one()
            return SubscriptionOut(
                id=existing_sub.id,
                subscriber_id=existing_sub.subscriber_id,
                creator_id=existing_sub.creator_id,
                tier_name=existing_sub.tier_name,
                price_amount=int(existing_sub.price_amount),
                status=existing_sub.status,
                current_period_end=existing_sub.current_period_end,
                created_at=existing_sub.created_at,
            )

        sub = CreatorSubscription(
            id=sub_id,
            subscriber_id=subscriber_id,
            creator_id=payload.creator_id,
            tier_name=payload.tier_name,
            price_amount=payload.price_amount,
            status="ACTIVE",
            current_period_end=datetime.now(UTC) + timedelta(days=30),
        )
        self._session.add(sub)
        await self._session.commit()
        return SubscriptionOut(
            id=sub.id,
            subscriber_id=sub.subscriber_id,
            creator_id=sub.creator_id,
            tier_name=sub.tier_name,
            price_amount=int(sub.price_amount),
            status=sub.status,
            current_period_end=sub.current_period_end,
            created_at=sub.created_at,
        )

    async def list_subscriptions(self, user_id: uuid.UUID) -> list[SubscriptionOut]:
        rows = (
            (
                await self._session.execute(
                    select(CreatorSubscription)
                    .where(
                        (CreatorSubscription.subscriber_id == user_id)
                        | (CreatorSubscription.creator_id == user_id)
                    )
                    .order_by(CreatorSubscription.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [
            SubscriptionOut(
                id=s.id,
                subscriber_id=s.subscriber_id,
                creator_id=s.creator_id,
                tier_name=s.tier_name,
                price_amount=int(s.price_amount),
                status=s.status,
                current_period_end=s.current_period_end,
                created_at=s.created_at,
            )
            for s in rows
        ]

    async def request_payout(
        self, user_id: uuid.UUID, payload: RequestPayoutInput, idempotency_key: str
    ) -> PayoutRequestOut:
        payout_key = f"payout:{idempotency_key}"
        existing_entry = (
            await self._session.execute(
                select(WalletLedgerEntry).where(WalletLedgerEntry.idempotency_key == payout_key)
            )
        ).scalar_one_or_none()
        if existing_entry is not None and existing_entry.reference_id is not None:
            payout = (
                await self._session.execute(
                    select(PayoutRequest).where(PayoutRequest.id == existing_entry.reference_id)
                )
            ).scalar_one()
            return self._to_payout_out(payout)

        await self._get_or_create_wallet(user_id, for_update=True)
        res = await self._session.execute(
            update(CreatorWallet)
            .where(
                CreatorWallet.user_id == user_id,
                CreatorWallet.available_balance >= payload.amount,
            )
            .values(
                available_balance=CreatorWallet.available_balance - payload.amount,
                pending_balance=CreatorWallet.pending_balance + payload.amount,
            )
        )
        if int(getattr(res, "rowcount", 0) or 0) != 1:
            await self._session.rollback()
            raise ValidationAppError(
                code="INSUFFICIENT_BALANCE",
                message="Số dư khả dụng không đủ để yêu cầu rút tiền.",
            )

        refreshed = (
            await self._session.execute(
                select(CreatorWallet).where(CreatorWallet.user_id == user_id)
            )
        ).scalar_one()

        payout = PayoutRequest(
            id=generate_uuid7(),
            user_id=user_id,
            amount=payload.amount,
            destination_info=payload.destination_info.strip(),
            status="PENDING",
        )
        self._session.add(payout)
        self._session.add(
            WalletLedgerEntry(
                id=generate_uuid7(),
                wallet_user_id=user_id,
                entry_type="PAYOUT_OUT",
                amount=-payload.amount,
                balance_after=int(refreshed.available_balance),
                reference_id=payout.id,
                note=f"Yêu cầu rút tiền tới {payout.destination_info[:100]}",
                idempotency_key=payout_key,
            )
        )
        await self._session.commit()
        return self._to_payout_out(payout)

    async def list_user_payouts(self, user_id: uuid.UUID) -> list[PayoutRequestOut]:
        rows = (
            (
                await self._session.execute(
                    select(PayoutRequest)
                    .where(PayoutRequest.user_id == user_id)
                    .order_by(PayoutRequest.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_payout_out(r) for r in rows]

    async def create_product(
        self, seller_id: uuid.UUID, payload: CommerceProductInput
    ) -> CommerceProductOut:
        product = CommerceProduct(
            id=generate_uuid7(),
            seller_id=seller_id,
            title=payload.title.strip(),
            price_amount=payload.price_amount,
            currency="VND",
            thumbnail_url=payload.thumbnail_url,
            external_or_shop_url=payload.external_or_shop_url.strip(),
            status="ACTIVE",
        )
        self._session.add(product)
        await self._session.commit()
        return self._to_product_out(product)

    async def list_products(self, seller_id: uuid.UUID | None = None) -> list[CommerceProductOut]:
        stmt = select(CommerceProduct).where(CommerceProduct.status == "ACTIVE")
        if seller_id is not None:
            stmt = stmt.where(CommerceProduct.seller_id == seller_id)
        rows = (
            (
                await self._session.execute(
                    stmt.order_by(CommerceProduct.created_at.desc()).limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_product_out(r) for r in rows]

    async def tag_post_product(
        self, user_id: uuid.UUID, post_id: uuid.UUID, payload: TagPostProductInput
    ) -> PostProductTagOut:
        if not await self._feed.is_post_author(post_id, user_id):
            raise ForbiddenError(
                code="NOT_POST_AUTHOR",
                message="Chỉ tác giả bài viết mới được gắn thẻ sản phẩm.",
            )
        product = (
            await self._session.execute(
                select(CommerceProduct).where(CommerceProduct.id == payload.product_id)
            )
        ).scalar_one_or_none()
        if product is None:
            raise NotFoundError(code="PRODUCT_NOT_FOUND", message="Không tìm thấy sản phẩm.")

        existing = (
            await self._session.execute(
                select(PostProductTag).where(
                    PostProductTag.post_id == post_id,
                    PostProductTag.product_id == payload.product_id,
                )
            )
        ).scalar_one_or_none()
        if existing is None:
            existing = PostProductTag(
                post_id=post_id,
                product_id=payload.product_id,
                timestamp_ms=payload.timestamp_ms,
                pos_x=payload.pos_x,
                pos_y=payload.pos_y,
            )
            self._session.add(existing)
        else:
            existing.timestamp_ms = payload.timestamp_ms
            existing.pos_x = payload.pos_x
            existing.pos_y = payload.pos_y

        await self._session.commit()
        return PostProductTagOut(
            post_id=post_id,
            product_id=product.id,
            product_title=product.title,
            price_amount=int(product.price_amount),
            external_or_shop_url=product.external_or_shop_url,
            timestamp_ms=existing.timestamp_ms,
            pos_x=existing.pos_x,
            pos_y=existing.pos_y,
        )

    async def list_post_product_tags(self, post_id: uuid.UUID) -> list[PostProductTagOut]:
        rows = (
            await self._session.execute(
                select(PostProductTag, CommerceProduct)
                .join(CommerceProduct, CommerceProduct.id == PostProductTag.product_id)
                .where(PostProductTag.post_id == post_id)
            )
        ).all()
        return [
            PostProductTagOut(
                post_id=tag.post_id,
                product_id=prod.id,
                product_title=prod.title,
                price_amount=int(prod.price_amount),
                external_or_shop_url=prod.external_or_shop_url,
                timestamp_ms=tag.timestamp_ms,
                pos_x=tag.pos_x,
                pos_y=tag.pos_y,
            )
            for tag, prod in rows
        ]

    @staticmethod
    def _to_order_out(row: CommerceOrder) -> CommerceOrderOut:
        return CommerceOrderOut(
            id=row.id,
            buyer_id=row.buyer_id,
            seller_id=row.seller_id,
            product_id=row.product_id,
            post_id=row.post_id,
            affiliate_creator_id=row.affiliate_creator_id,
            quantity=int(row.quantity),
            unit_price=int(row.unit_price),
            total_amount=int(row.total_amount),
            affiliate_commission=int(row.affiliate_commission),
            status=row.status,
            shipping_address=row.shipping_address,
            idempotency_key=row.idempotency_key,
            created_at=row.created_at,
        )

    async def create_commerce_order(
        self,
        buyer_id: uuid.UUID,
        payload: CreateCommerceOrderRequest,
        idempotency_key: str,
    ) -> CommerceOrderOut:
        order_key = f"order:{idempotency_key}"
        existing = (
            await self._session.execute(
                select(CommerceOrder).where(CommerceOrder.idempotency_key == order_key)
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.buyer_id != buyer_id:
                raise ConflictError(
                    code="IDEMPOTENCY_KEY_CONFLICT",
                    message="Idempotency-Key đã được dùng cho đơn hàng khác.",
                )
            return self._to_order_out(existing)

        product = (
            await self._session.execute(
                select(CommerceProduct).where(
                    CommerceProduct.id == payload.product_id,
                    CommerceProduct.status == "ACTIVE",
                )
            )
        ).scalar_one_or_none()
        if product is None:
            raise NotFoundError(
                code="PRODUCT_NOT_FOUND", message="Không tìm thấy sản phẩm đang mở bán."
            )
        if product.seller_id == buyer_id:
            raise ValidationAppError(
                code="SELF_ORDER_FORBIDDEN",
                message="Không thể tự đặt mua sản phẩm của chính mình.",
            )

        affiliate_creator_id: uuid.UUID | None = None
        commission = 0
        unit_price = int(product.price_amount)
        total_amount = unit_price * payload.quantity

        if payload.post_id is not None:
            tag_exists = (
                await self._session.execute(
                    select(PostProductTag.product_id).where(
                        PostProductTag.post_id == payload.post_id,
                        PostProductTag.product_id == product.id,
                    )
                )
            ).scalar_one_or_none()
            if tag_exists is not None:
                author_id = await self._feed.get_post_author_id(payload.post_id)
                if author_id is not None and author_id not in (product.seller_id, buyer_id):
                    affiliate_creator_id = author_id
                    commission = total_amount // 10

        seller_net = total_amount - commission
        wallet_ids = {buyer_id, product.seller_id}
        if affiliate_creator_id is not None:
            wallet_ids.add(affiliate_creator_id)
        for uid in sorted(wallet_ids, key=str):
            await self._get_or_create_wallet(uid, for_update=True)

        res = await self._session.execute(
            update(CreatorWallet)
            .where(
                CreatorWallet.user_id == buyer_id,
                CreatorWallet.available_balance >= total_amount,
            )
            .values(available_balance=CreatorWallet.available_balance - total_amount)
        )
        if int(getattr(res, "rowcount", 0) or 0) != 1:
            await self._session.rollback()
            raise ValidationAppError(
                code="INSUFFICIENT_BALANCE",
                message="Số dư Ví VYRO không đủ để thanh toán đơn hàng này.",
            )

        await self._session.execute(
            update(CreatorWallet)
            .where(CreatorWallet.user_id == product.seller_id)
            .values(available_balance=CreatorWallet.available_balance + seller_net)
        )
        if affiliate_creator_id is not None and commission > 0:
            await self._session.execute(
                update(CreatorWallet)
                .where(CreatorWallet.user_id == affiliate_creator_id)
                .values(available_balance=CreatorWallet.available_balance + commission)
            )

        order_id = generate_uuid7()
        order = CommerceOrder(
            id=order_id,
            buyer_id=buyer_id,
            seller_id=product.seller_id,
            product_id=product.id,
            post_id=payload.post_id,
            affiliate_creator_id=affiliate_creator_id,
            quantity=payload.quantity,
            unit_price=unit_price,
            total_amount=total_amount,
            affiliate_commission=commission,
            status="PAID",
            shipping_address=payload.shipping_address.strip(),
            idempotency_key=order_key,
        )
        self._session.add(order)

        buyer_bal = int(
            (
                await self._session.execute(
                    select(CreatorWallet.available_balance).where(CreatorWallet.user_id == buyer_id)
                )
            ).scalar_one()
        )
        seller_bal = int(
            (
                await self._session.execute(
                    select(CreatorWallet.available_balance).where(
                        CreatorWallet.user_id == product.seller_id
                    )
                )
            ).scalar_one()
        )

        self._session.add(
            WalletLedgerEntry(
                id=generate_uuid7(),
                wallet_user_id=buyer_id,
                entry_type="ORDER_OUT",
                amount=-total_amount,
                balance_after=buyer_bal,
                reference_id=order_id,
                counterparty_user_id=product.seller_id,
                note=f"Thanh toán {payload.quantity}x {product.title[:80]}",
                idempotency_key=f"{order_key}:buyer",
            )
        )
        self._session.add(
            WalletLedgerEntry(
                id=generate_uuid7(),
                wallet_user_id=product.seller_id,
                entry_type="ORDER_IN",
                amount=seller_net,
                balance_after=seller_bal,
                reference_id=order_id,
                counterparty_user_id=buyer_id,
                note=f"Doanh thu bán {payload.quantity}x {product.title[:80]}",
                idempotency_key=f"{order_key}:seller",
            )
        )
        if affiliate_creator_id is not None and commission > 0:
            aff_bal = int(
                (
                    await self._session.execute(
                        select(CreatorWallet.available_balance).where(
                            CreatorWallet.user_id == affiliate_creator_id
                        )
                    )
                ).scalar_one()
            )
            self._session.add(
                WalletLedgerEntry(
                    id=generate_uuid7(),
                    wallet_user_id=affiliate_creator_id,
                    entry_type="AD_SHARE",
                    amount=commission,
                    balance_after=aff_bal,
                    reference_id=order_id,
                    counterparty_user_id=buyer_id,
                    note=f"Hoa hồng Affiliate 10% từ {product.title[:80]}",
                    idempotency_key=f"{order_key}:aff",
                )
            )

        await self._session.commit()
        return self._to_order_out(order)

    async def list_commerce_orders(self, user_id: uuid.UUID) -> list[CommerceOrderOut]:
        rows = (
            (
                await self._session.execute(
                    select(CommerceOrder)
                    .where(
                        (CommerceOrder.buyer_id == user_id)
                        | (CommerceOrder.seller_id == user_id)
                        | (CommerceOrder.affiliate_creator_id == user_id)
                    )
                    .order_by(CommerceOrder.created_at.desc())
                    .limit(50)
                )
            )
            .scalars()
            .all()
        )
        return [self._to_order_out(r) for r in rows]

    async def fulfill_commerce_order(
        self, seller_id: uuid.UUID, order_id: uuid.UUID
    ) -> CommerceOrderOut:
        order = (
            await self._session.execute(select(CommerceOrder).where(CommerceOrder.id == order_id))
        ).scalar_one_or_none()
        if order is None:
            raise NotFoundError(code="ORDER_NOT_FOUND", message="Không tìm thấy đơn hàng.")
        if order.seller_id != seller_id:
            raise ForbiddenError(
                code="NOT_ORDER_SELLER", message="Chỉ người bán mới được cập nhật trạng thái đơn."
            )
        if order.status != "PAID":
            raise ConflictError(
                code="ORDER_STATUS_CONFLICT", message="Chỉ đơn PAID mới có thể xác nhận giao."
            )
        order.status = "FULFILLED"
        await self._session.commit()
        return self._to_order_out(order)
