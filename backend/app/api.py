"""Collects every module router. Paths here are relative to /api/v1."""

from fastapi import APIRouter

from app.addresses.router import router as addresses_router
from app.admin.router import router as admin_router
from app.cart.router import router as cart_router
from app.catalog.router import router as catalog_router
from app.delivery.router import router as delivery_router
from app.identity.router import router as identity_router
from app.ledger.router import router as ledger_router
from app.notifications.router import router as notifications_router
from app.orders.router import router as orders_router
from app.payments.router import router as payments_router
from app.payouts.router import router as payouts_router
from app.pricing.router import router as pricing_router
from app.profiles.router import router as profiles_router
from app.recommendations.router import router as recommendations_router
from app.search.router import router as search_router
from app.stores.router import router as stores_router
from app.support.router import router as support_router
from app.tracking.router import router as tracking_router
from app.tryon.router import router as tryon_router

api_router = APIRouter()
for router in (
    identity_router,
    profiles_router,
    addresses_router,
    stores_router,
    catalog_router,
    search_router,
    cart_router,
    pricing_router,
    orders_router,
    payments_router,
    delivery_router,
    tracking_router,
    notifications_router,
    ledger_router,
    payouts_router,
    support_router,
    admin_router,
    recommendations_router,
    tryon_router,
):
    api_router.include_router(router)
