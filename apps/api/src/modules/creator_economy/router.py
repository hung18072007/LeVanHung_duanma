import uuid
from typing import Literal

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared.database import get_db_session
from core_shared.exceptions import ValidationAppError
from core_shared.schemas import ApiResponse
from modules.creator_economy.schemas import (
    CommerceOrderOut,
    CommerceProductInput,
    CommerceProductOut,
    CreateCommerceOrderRequest,
    CreatorAnalyticsOverviewOut,
    GiftReceiptOut,
    PayoutRequestOut,
    PostProductTagOut,
    RequestPayoutInput,
    SendGiftRequest,
    SubscribeCreatorRequest,
    SubscriptionOut,
    TagPostProductInput,
    TopupWalletRequest,
    UpdateMonetizationRequest,
    WalletLedgerEntryOut,
    WalletOut,
)
from modules.creator_economy.service import CreatorEconomyService
from modules.users_auth.dependencies import AuthenticatedUser, get_current_user

router = APIRouter(tags=["Creator Economy & Commerce Hooks"])


def _resolve_idempotency_key(header_key: str | None, body_key: str | None) -> str:
    key = (header_key or body_key or "").strip()
    if len(key) < 4:
        raise ValidationAppError(
            code="IDEMPOTENCY_KEY_REQUIRED",
            message="Giao dịch ví bắt buộc phải cung cấp Idempotency-Key hợp lệ.",
        )
    return key[:120]


@router.get("/creator/analytics/overview", response_model=ApiResponse[CreatorAnalyticsOverviewOut])
async def get_creator_analytics_overview(
    range: Literal["7d", "30d", "90d"] = Query(default="30d"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CreatorAnalyticsOverviewOut]:
    data = await CreatorEconomyService(session).get_analytics_overview(
        current_user.id, range_key=range
    )
    return ApiResponse.ok(data)


@router.post("/creator/analytics/rollup", response_model=ApiResponse[dict[str, int]])
async def trigger_creator_rollup(
    days: int = Query(default=30, ge=1, le=90),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[dict[str, int]]:
    updated = await CreatorEconomyService(session).rollup_creator_daily_stats(
        current_user.id, days=days
    )
    return ApiResponse.ok({"days_updated": updated})


@router.get("/creator/wallet", response_model=ApiResponse[WalletOut])
async def get_creator_wallet(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[WalletOut]:
    return ApiResponse.ok(await CreatorEconomyService(session).get_wallet(current_user.id))


@router.patch("/creator/wallet/monetization", response_model=ApiResponse[WalletOut])
async def update_monetization_status(
    payload: UpdateMonetizationRequest,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[WalletOut]:
    return ApiResponse.ok(
        await CreatorEconomyService(session).update_monetization(
            current_user.id, payload.monetization_enabled
        )
    )


@router.get("/creator/wallet/ledger", response_model=ApiResponse[list[WalletLedgerEntryOut]])
async def list_wallet_ledger(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[WalletLedgerEntryOut]]:
    return ApiResponse.ok(
        await CreatorEconomyService(session).list_ledger(current_user.id, limit=limit)
    )


@router.post("/creator/wallet/topup", response_model=ApiResponse[WalletLedgerEntryOut])
async def topup_creator_wallet(
    payload: TopupWalletRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[WalletLedgerEntryOut]:
    key = _resolve_idempotency_key(idempotency_key_header, payload.idempotency_key)
    return ApiResponse.ok(
        await CreatorEconomyService(session).topup_wallet(current_user.id, payload, key)
    )


@router.post("/creator/gifts/send", response_model=ApiResponse[GiftReceiptOut])
async def send_virtual_gift(
    payload: SendGiftRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[GiftReceiptOut]:
    key = _resolve_idempotency_key(idempotency_key_header, payload.idempotency_key)
    return ApiResponse.ok(
        await CreatorEconomyService(session).send_gift(current_user.id, payload, key)
    )


@router.post("/creator/subscriptions", response_model=ApiResponse[SubscriptionOut])
async def subscribe_to_creator(
    payload: SubscribeCreatorRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[SubscriptionOut]:
    key = _resolve_idempotency_key(idempotency_key_header, payload.idempotency_key)
    return ApiResponse.ok(
        await CreatorEconomyService(session).subscribe_creator(current_user.id, payload, key)
    )


@router.get("/creator/subscriptions", response_model=ApiResponse[list[SubscriptionOut]])
async def list_creator_subscriptions(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[SubscriptionOut]]:
    return ApiResponse.ok(await CreatorEconomyService(session).list_subscriptions(current_user.id))


@router.post("/creator/payouts", response_model=ApiResponse[PayoutRequestOut])
async def request_creator_payout(
    payload: RequestPayoutInput,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PayoutRequestOut]:
    key = _resolve_idempotency_key(idempotency_key_header, payload.idempotency_key)
    return ApiResponse.ok(
        await CreatorEconomyService(session).request_payout(current_user.id, payload, key)
    )


@router.get("/creator/payouts", response_model=ApiResponse[list[PayoutRequestOut]])
async def list_creator_payouts(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PayoutRequestOut]]:
    return ApiResponse.ok(await CreatorEconomyService(session).list_user_payouts(current_user.id))


@router.get("/commerce/products", response_model=ApiResponse[list[CommerceProductOut]])
async def list_commerce_products(
    seller_id: uuid.UUID | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CommerceProductOut]]:
    return ApiResponse.ok(await CreatorEconomyService(session).list_products(seller_id=seller_id))


@router.post("/commerce/products", response_model=ApiResponse[CommerceProductOut])
async def create_commerce_product(
    payload: CommerceProductInput,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CommerceProductOut]:
    return ApiResponse.ok(
        await CreatorEconomyService(session).create_product(current_user.id, payload)
    )


@router.post("/posts/{post_id}/product-tags", response_model=ApiResponse[PostProductTagOut])
async def tag_product_on_post(
    post_id: uuid.UUID,
    payload: TagPostProductInput,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[PostProductTagOut]:
    return ApiResponse.ok(
        await CreatorEconomyService(session).tag_post_product(current_user.id, post_id, payload)
    )


@router.get("/posts/{post_id}/product-tags", response_model=ApiResponse[list[PostProductTagOut]])
async def get_post_product_tags(
    post_id: uuid.UUID,
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[PostProductTagOut]]:
    return ApiResponse.ok(await CreatorEconomyService(session).list_post_product_tags(post_id))


@router.post("/commerce/orders", response_model=ApiResponse[CommerceOrderOut])
async def create_commerce_order(
    payload: CreateCommerceOrderRequest,
    idempotency_key_header: str | None = Header(default=None, alias="Idempotency-Key"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CommerceOrderOut]:
    key = _resolve_idempotency_key(idempotency_key_header, payload.idempotency_key)
    return ApiResponse.ok(
        await CreatorEconomyService(session).create_commerce_order(current_user.id, payload, key)
    )


@router.get("/commerce/orders", response_model=ApiResponse[list[CommerceOrderOut]])
async def list_commerce_orders(
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[list[CommerceOrderOut]]:
    return ApiResponse.ok(
        await CreatorEconomyService(session).list_commerce_orders(current_user.id)
    )


@router.patch("/commerce/orders/{order_id}/fulfill", response_model=ApiResponse[CommerceOrderOut])
async def fulfill_commerce_order(
    order_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(get_current_user),
    session: AsyncSession = Depends(get_db_session),
) -> ApiResponse[CommerceOrderOut]:
    return ApiResponse.ok(
        await CreatorEconomyService(session).fulfill_commerce_order(current_user.id, order_id)
    )
