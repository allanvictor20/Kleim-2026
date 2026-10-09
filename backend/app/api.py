"""Collects every module router. Paths here are relative to /api/v1."""

from fastapi import APIRouter

from app.addresses.router import router as addresses_router
from app.identity.router import router as identity_router
from app.profiles.router import router as profiles_router

api_router = APIRouter()
for router in (identity_router, profiles_router, addresses_router):
    api_router.include_router(router)
