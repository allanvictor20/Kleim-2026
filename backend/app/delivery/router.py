import asyncio
import contextlib
import json
import logging
import uuid

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_session, sessionmaker
from app.core.errors import DomainError
from app.core.geo import GeoPoint, point_latlng
from app.core.redis import get_redis
from app.delivery import repository, service, views
from app.delivery.schemas import (
    ArriveInput,
    AssignInput,
    AvailabilityInput,
    CodeInput,
    CompleteInput,
    DeliveryJob,
    FailInput,
    OpsActionInput,
    ReissueInput,
    RiderDeliveries,
    RiderProfileInput,
    RiderProfileOut,
)
from app.identity.deps import require_rider, require_role, require_support, user_from_token
from app.identity.service import CurrentUser

log = logging.getLogger("kleim.rider_ws")
router = APIRouter()
rider_any = require_role("rider", allow_pending=True)


def _profile_out(p: object) -> RiderProfileOut:
    from app.delivery.models import RiderProfile

    assert isinstance(p, RiderProfile)
    ll = point_latlng(p.current_location)
    return RiderProfileOut(
        online=p.availability_status == "online",
        vehicle_type=p.vehicle_type,
        plate_number=p.plate_number,
        id_verified=p.id_verified,
        cash_limit=p.cash_limit,
        kyc_status=p.kyc_status,
        location=GeoPoint(lat=ll[0], lng=ll[1]) if ll else None,
        last_location_at=p.last_location_at,
    )


@router.get("/rider/profile", response_model=RiderProfileOut, tags=["Rider"], summary="Rider profile")
async def get_profile(
    user: CurrentUser = Depends(rider_any), session: AsyncSession = Depends(get_session)
) -> RiderProfileOut:
    profile = await service.ensure_profile(session, user.id)
    await session.commit()
    return _profile_out(profile)


@router.patch(
    "/rider/profile",
    response_model=RiderProfileOut,
    tags=["Rider"],
    summary="Vehicle, plate and verification documents",
)
async def update_profile(
    body: RiderProfileInput,
    user: CurrentUser = Depends(rider_any),
    session: AsyncSession = Depends(get_session),
) -> RiderProfileOut:
    return _profile_out(await service.update_profile(session, user, body.model_dump(exclude_unset=True)))


@router.patch(
    "/rider/availability", response_model=RiderProfileOut, tags=["Rider"], summary="Go online or offline"
)
async def availability(
    body: AvailabilityInput,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> RiderProfileOut:
    loc = (body.location.lat, body.location.lng) if body.location else None
    return _profile_out(await service.set_availability(session, user, body.online, loc))


@router.get(
    "/rider/deliveries",
    response_model=RiderDeliveries,
    tags=["Rider"],
    summary="Open offer, current job and recent jobs",
)
async def rider_deliveries(
    user: CurrentUser = Depends(require_rider), session: AsyncSession = Depends(get_session)
) -> RiderDeliveries:
    offer = await repository.open_offer_for_rider(session, user.id)
    current = await repository.active_for_rider(session, user.id)
    offer_job = None
    if offer is not None:
        offer_job = await views.job(
            session, await service.get_delivery(session, offer.delivery_id), offer.expires_at
        )
    return RiderDeliveries(
        offer=offer_job,
        current=await views.job(session, current) if current else None,
        recent=[j for j in await views.recent_jobs(session, user.id) if not current or j.id != current.id][
            :10
        ],
    )


async def _job(session: AsyncSession, d: object) -> DeliveryJob:
    from app.delivery.models import Delivery

    assert isinstance(d, Delivery)
    return await views.job(session, d)


@router.post(
    "/rider/deliveries/{delivery_id}/accept",
    response_model=DeliveryJob,
    tags=["Rider"],
    summary="Accept the offer",
)
async def rider_accept(
    delivery_id: uuid.UUID,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.accept_offer(session, user, delivery_id))


@router.post(
    "/rider/deliveries/{delivery_id}/decline", status_code=204, tags=["Rider"], summary="Decline the offer"
)
async def rider_decline(
    delivery_id: uuid.UUID,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.decline_offer(session, user, delivery_id)


@router.post(
    "/rider/deliveries/{delivery_id}/arrive",
    response_model=DeliveryJob,
    tags=["Rider"],
    summary="Arrived at pickup or drop-off",
)
async def rider_arrive(
    delivery_id: uuid.UUID,
    body: ArriveInput,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.arrive(session, user, delivery_id, body.stage))


@router.post(
    "/rider/deliveries/{delivery_id}/pickup",
    response_model=DeliveryJob,
    tags=["Rider"],
    summary="Confirm pickup with the store's code",
)
async def rider_pickup(
    delivery_id: uuid.UUID,
    body: CodeInput,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.pickup(session, user, delivery_id, body.code))


@router.post(
    "/rider/deliveries/{delivery_id}/complete",
    response_model=DeliveryJob,
    tags=["Rider"],
    summary="Item outcomes plus the customer's drop-off code",
)
async def rider_complete(
    delivery_id: uuid.UUID,
    body: CompleteInput,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    returned: dict[uuid.UUID, tuple[int, str | None]] = {
        i.id: (i.returned_quantity, i.reason) for i in body.items
    }
    return await _job(session, await service.complete(session, user, delivery_id, body.code, returned))


@router.post(
    "/rider/deliveries/{delivery_id}/fail",
    response_model=DeliveryJob,
    tags=["Rider"],
    summary="Delivery failed: unreachable, refused, unsafe or other",
)
async def rider_fail(
    delivery_id: uuid.UUID,
    body: FailInput,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.fail(session, user, delivery_id, body.reason, body.note))


@router.post(
    "/rider/deliveries/{delivery_id}/return-items",
    response_model=DeliveryJob,
    tags=["Rider"],
    summary="Confirm the return with the store's return code",
)
async def rider_return_items(
    delivery_id: uuid.UUID,
    body: CodeInput,
    user: CurrentUser = Depends(require_rider),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.return_items(session, user, delivery_id, body.code))


@router.post(
    "/ops/deliveries/{delivery_id}/assign",
    response_model=DeliveryJob,
    tags=["Operations"],
    summary="Assign or reassign a rider",
)
async def ops_assign(
    delivery_id: uuid.UUID,
    body: AssignInput,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.assign(session, delivery_id, body.rider_id, user.id))


@router.post(
    "/ops/deliveries/{delivery_id}/reattempt",
    response_model=DeliveryJob,
    tags=["Operations"],
    summary="Send a failed delivery out again",
)
async def ops_reattempt(
    delivery_id: uuid.UUID,
    body: OpsActionInput,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.ops_reattempt(session, delivery_id, user.id, body.reason))


@router.post(
    "/ops/deliveries/{delivery_id}/return",
    response_model=DeliveryJob,
    tags=["Operations"],
    summary="Return a failed delivery to the store",
)
async def ops_return_to_store(
    delivery_id: uuid.UUID,
    body: OpsActionInput,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.ops_return(session, delivery_id, user.id, body.reason))


@router.post(
    "/ops/deliveries/{delivery_id}/reissue-code",
    response_model=DeliveryJob,
    tags=["Operations"],
    summary="Reissue a pickup, drop-off or return code (audited)",
)
async def ops_reissue_code(
    delivery_id: uuid.UUID,
    body: ReissueInput,
    user: CurrentUser = Depends(require_support),
    session: AsyncSession = Depends(get_session),
) -> DeliveryJob:
    return await _job(session, await service.reissue_code(session, delivery_id, body.kind, user.id))


@router.websocket("/rider/ws")
async def rider_ws(ws: WebSocket, access_token: str = Query(default="")) -> None:
    """Offers in, location out (ADR-009). Redis pub/sub fans offers out across API instances."""
    async with sessionmaker()() as session:
        try:
            user = await user_from_token(session, access_token)
        except DomainError:
            await ws.close(code=4401)
            return
    if not user.has("rider"):
        await ws.close(code=4403)
        return
    await ws.accept()
    pubsub = get_redis().pubsub()
    await pubsub.subscribe(f"rider:{user.id}")

    async def server_to_rider() -> None:
        while True:
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
            if message and message.get("type") == "message":
                await ws.send_text(str(message["data"]))
            await asyncio.sleep(0.05)

    async def rider_to_server() -> None:
        while True:
            raw = await ws.receive_text()
            try:
                data = json.loads(raw)
                if data.get("type") == "location":
                    point = GeoPoint(lat=data["lat"], lng=data["lng"])
                    async with sessionmaker()() as s:
                        await service.record_location(s, user.id, point.lat, point.lng)
                    await ws.send_text(json.dumps({"type": "location.ack"}))
                elif data.get("type") == "ping":
                    await ws.send_text(json.dumps({"type": "pong"}))
            except (ValueError, KeyError, ValidationError):
                await ws.send_text(json.dumps({"type": "error", "message": "Unreadable message"}))

    tasks = [asyncio.create_task(server_to_rider()), asyncio.create_task(rider_to_server())]
    try:
        await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
    except WebSocketDisconnect:
        pass
    finally:
        for t in tasks:
            t.cancel()
        with contextlib.suppress(Exception):
            await pubsub.unsubscribe(f"rider:{user.id}")
            await pubsub.aclose()
