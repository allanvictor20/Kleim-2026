import uuid
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.admin import service
from app.catalog import service as catalog
from app.catalog.schemas import SellerProduct
from app.core.db import get_session
from app.core.geo import GeoPoint
from app.core.schemas import RequestModel
from app.identity.deps import require_admin, require_finance, require_support
from app.identity.service import CurrentUser
from app.orders.schemas import OrderOut
from app.orders.views import order_out
from app.payments import service as payments
from app.pricing import service as pricing
from app.pricing.schemas import CouponInput, CouponOut, ZoneInput, ZoneOut
from app.stores import service as stores
from app.stores.schemas import SellerStoreOut

router = APIRouter()


class Decision(RequestModel):
    reason: str | None = Field(default=None, max_length=300)


class StoreDecision(RequestModel):
    status: Literal["active", "suspended"]
    reason: str = Field(min_length=3, max_length=300)


class SellerApplicant(BaseModel):
    user_id: uuid.UUID
    phone: str
    role_status: str
    applied_at: datetime
    stores: list[SellerStoreOut]


class RiderApplicant(BaseModel):
    user_id: uuid.UUID
    phone: str
    applied_at: datetime
    vehicle_type: str | None
    plate_number: str | None
    kyc_documents: dict[str, Any] | None
    kyc_status: str


class Moderation(RequestModel):
    action: Literal["approve", "hide", "remove"]
    reason: str = Field(min_length=3, max_length=300)


class ExceptionItem(BaseModel):
    type: str
    title: str
    detail: str
    since: datetime
    order_id: uuid.UUID | None
    delivery_id: uuid.UUID | None
    target_id: uuid.UUID
    actions: list[str]


class DismissInput(RequestModel):
    type: str
    target_id: uuid.UUID
    note: str = Field(min_length=3, max_length=300)


class ConfigItem(BaseModel):
    key: str
    value: Any
    default: Any
    kind: str
    group: str
    description: str
    minimum: float | None
    maximum: float | None


class ConfigUpdate(RequestModel):
    changes: dict[str, Any] = Field(min_length=1)
    effective_from: datetime | None = None


class CouponActive(RequestModel):
    active: bool


class AuditOut(BaseModel):
    id: uuid.UUID
    actor_user_id: uuid.UUID | None
    action: str
    target_type: str
    target_id: uuid.UUID
    before: dict[str, Any] | None
    after: dict[str, Any] | None
    created_at: datetime


class RefundMark(RequestModel):
    status: Literal["succeeded", "failed"]
    reference: str | None = Field(default=None, max_length=80)


class RefundOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID | None
    amount: int
    reason: str
    status: str
    reference: str | None
    created_at: datetime


class OnlineRider(BaseModel):
    user_id: uuid.UUID
    location: GeoPoint | None
    last_location_at: datetime | None


# ------------------------------------------------------------------ approvals and moderation


@router.get(
    "/admin/sellers/pending",
    response_model=list[SellerApplicant],
    tags=["Admin"],
    summary="Seller approvals queue with stores and KYC",
)
async def pending_sellers(
    user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[SellerApplicant]:
    return [SellerApplicant(**row) for row in await service.pending_sellers(session)]


@router.post(
    "/admin/sellers/{user_id}/approve",
    status_code=204,
    tags=["Admin"],
    summary="Approve a seller and activate their stores",
)
async def approve_seller(
    user_id: uuid.UUID,
    body: Decision,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decide_seller(session, user_id, True, body.reason, user.id)


@router.post(
    "/admin/sellers/{user_id}/suspend",
    status_code=204,
    tags=["Admin"],
    summary="Suspend a seller and their stores",
)
async def suspend_seller(
    user_id: uuid.UUID,
    body: Decision,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decide_seller(session, user_id, False, body.reason, user.id)


@router.post(
    "/admin/stores/{store_id}/status",
    status_code=204,
    tags=["Admin"],
    summary="Activate or suspend one store",
)
async def store_status(
    store_id: uuid.UUID,
    body: StoreDecision,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decide_store(session, store_id, body.status, body.reason, user.id)


@router.get(
    "/admin/riders/pending",
    response_model=list[RiderApplicant],
    tags=["Admin"],
    summary="Rider approvals queue",
)
async def pending_riders(
    user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[RiderApplicant]:
    return [RiderApplicant(**row) for row in await service.pending_riders(session)]


@router.post("/admin/riders/{user_id}/approve", status_code=204, tags=["Admin"], summary="Approve a rider")
async def approve_rider(
    user_id: uuid.UUID,
    body: Decision,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decide_rider(session, user_id, True, body.reason, user.id)


@router.post("/admin/riders/{user_id}/suspend", status_code=204, tags=["Admin"], summary="Suspend a rider")
async def suspend_rider(
    user_id: uuid.UUID,
    body: Decision,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decide_rider(session, user_id, False, body.reason, user.id)


@router.get(
    "/admin/products/moderation",
    response_model=list[SellerProduct],
    tags=["Admin"],
    summary="Newest listings for review",
)
async def moderation_queue(
    user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[SellerProduct]:
    products = await service.moderation_queue(session)
    names = {s.id: s.name for s in await stores.active_stores(session)}
    return [catalog.seller_product(p, names.get(p.store_id, "")) for p in products]


@router.post(
    "/admin/products/{product_id}/moderate",
    response_model=SellerProduct,
    tags=["Admin"],
    summary="Approve, hide or remove a product with a reason",
)
async def moderate(
    product_id: uuid.UUID,
    body: Moderation,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> SellerProduct:
    product = await service.moderate_product(session, product_id, body.action, body.reason, user.id)
    return catalog.seller_product(product, (await stores.get_data(session, product.store_id)).name)


# ------------------------------------------------------------------ operations


@router.get(
    "/ops/exceptions",
    response_model=list[ExceptionItem],
    tags=["Operations"],
    summary="Exceptions queue, oldest first",
)
async def exceptions(
    user: CurrentUser = Depends(require_support), session: AsyncSession = Depends(get_session)
) -> list[ExceptionItem]:
    return [ExceptionItem(**i) for i in await service.exceptions(session)]


@router.post("/ops/exceptions/dismiss", status_code=204, tags=["Operations"], summary="Dismiss an exception")
async def dismiss(
    body: DismissInput,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.dismiss(session, body.type, body.target_id, body.note, user.id)


@router.get("/ops/orders", response_model=list[OrderOut], tags=["Operations"], summary="Live orders")
async def live_orders(
    user: CurrentUser = Depends(require_support), session: AsyncSession = Depends(get_session)
) -> list[OrderOut]:
    return [await order_out(session, o, "staff") for o in await service.live_orders(session)]


@router.get(
    "/ops/riders/online",
    response_model=list[OnlineRider],
    tags=["Operations"],
    summary="Online riders for manual assignment",
)
async def online_riders(
    user: CurrentUser = Depends(require_support), session: AsyncSession = Depends(get_session)
) -> list[OnlineRider]:
    from app.core.geo import point_latlng
    from app.delivery import service as delivery

    out = []
    for p in await delivery.online_riders(session):
        ll = point_latlng(p.current_location)
        out.append(
            OnlineRider(
                user_id=p.user_id,
                location=GeoPoint(lat=ll[0], lng=ll[1]) if ll else None,
                last_location_at=p.last_location_at,
            )
        )
    return out


@router.get(
    "/ops/orders/{order_id}/refunds",
    response_model=list[RefundOut],
    tags=["Operations"],
    summary="Refunds for an order",
)
async def order_refunds(
    order_id: uuid.UUID,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> list[RefundOut]:
    return [
        RefundOut.model_validate(r, from_attributes=True)
        for r in await payments.refunds_for_order(session, order_id)
    ]


@router.post(
    "/finance/refunds/{refund_id}/mark",
    response_model=RefundOut,
    tags=["Finance"],
    summary="Record that a refund was paid (or failed)",
)
async def mark_refund(
    refund_id: uuid.UUID,
    body: RefundMark,
    user: CurrentUser = Depends(require_finance),
    session: AsyncSession = Depends(get_session),
) -> RefundOut:
    refund = await payments.mark_refund(session, refund_id, body.status, body.reference, user.id)
    return RefundOut.model_validate(refund, from_attributes=True)


# ------------------------------------------------------------------ configuration, zones, coupons, audit


@router.get(
    "/admin/config",
    response_model=list[ConfigItem],
    tags=["Admin"],
    summary="Fees, commission, timers and limits",
)
async def get_config(
    user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[ConfigItem]:
    return [ConfigItem(**c) for c in await service.config_view(session)]


@router.put(
    "/admin/config",
    response_model=list[ConfigItem],
    tags=["Admin"],
    summary="Change settings (validated, versioned, audited; new orders only)",
)
async def put_config(
    body: ConfigUpdate,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[ConfigItem]:
    return [
        ConfigItem(**c)
        for c in await service.update_config(session, body.changes, body.effective_from, user.id)
    ]


def _zone(z: object) -> ZoneOut:
    from app.pricing.models import DeliveryZone

    assert isinstance(z, DeliveryZone)
    return ZoneOut(
        id=z.id,
        name=z.name,
        surcharge=z.surcharge,
        active=z.active,
        area=[GeoPoint(lat=a, lng=b) for a, b in pricing.zone_ring(z)],
    )


@router.get("/admin/zones", response_model=list[ZoneOut], tags=["Admin"], summary="Delivery zones")
async def list_zones(
    user: CurrentUser = Depends(require_support), session: AsyncSession = Depends(get_session)
) -> list[ZoneOut]:
    return [_zone(z) for z in await pricing.list_zones(session)]


@router.post("/admin/zones", response_model=ZoneOut, status_code=201, tags=["Admin"], summary="Create a zone")
async def create_zone(
    body: ZoneInput, user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> ZoneOut:
    zone = await pricing.save_zone(
        session,
        zone_id=None,
        name=body.name,
        ring=[(p.lat, p.lng) for p in body.area],
        surcharge=body.surcharge,
        active=body.active,
        actor_id=user.id,
    )
    return _zone(zone)


@router.put("/admin/zones/{zone_id}", response_model=ZoneOut, tags=["Admin"], summary="Edit or pause a zone")
async def update_zone(
    zone_id: uuid.UUID,
    body: ZoneInput,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> ZoneOut:
    zone = await pricing.save_zone(
        session,
        zone_id=zone_id,
        name=body.name,
        ring=[(p.lat, p.lng) for p in body.area],
        surcharge=body.surcharge,
        active=body.active,
        actor_id=user.id,
    )
    return _zone(zone)


@router.get("/admin/coupons", response_model=list[CouponOut], tags=["Admin"], summary="Coupons")
async def list_coupons(
    user: CurrentUser = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> list[CouponOut]:
    return [CouponOut.model_validate(c, from_attributes=True) for c in await pricing.list_coupons(session)]


@router.post(
    "/admin/coupons", response_model=CouponOut, status_code=201, tags=["Admin"], summary="Create a coupon"
)
async def create_coupon(
    body: CouponInput,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> CouponOut:
    coupon = await pricing.create_coupon(session, body.model_dump(), user.id)
    return CouponOut.model_validate(coupon, from_attributes=True)


@router.patch(
    "/admin/coupons/{coupon_id}",
    response_model=CouponOut,
    tags=["Admin"],
    summary="Activate or deactivate a coupon",
)
async def set_coupon(
    coupon_id: uuid.UUID,
    body: CouponActive,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> CouponOut:
    coupon = await pricing.set_coupon_active(session, coupon_id, body.active, user.id)
    return CouponOut.model_validate(coupon, from_attributes=True)


@router.get("/admin/audit", response_model=list[AuditOut], tags=["Admin"], summary="Audit log with filters")
async def audit_log(
    actor_user_id: uuid.UUID | None = None,
    action: str | None = Query(default=None, max_length=60),
    target_type: str | None = Query(default=None, max_length=40),
    target_id: uuid.UUID | None = None,
    before: datetime | None = None,
    user: CurrentUser = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> list[AuditOut]:
    rows = await service.get_audit(
        session,
        actor_user_id=actor_user_id,
        action=action,
        target_type=target_type,
        target_id=target_id,
        before=before,
        limit=100,
    )
    return [AuditOut.model_validate(r, from_attributes=True) for r in rows]
