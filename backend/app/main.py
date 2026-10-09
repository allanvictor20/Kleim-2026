"""FastAPI application factory. All module routers are mounted under /api/v1."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app import wiring
from app.api import api_router
from app.core.config import settings
from app.core.db import sessionmaker
from app.core.errors import install_error_handlers
from app.core.idempotency import IdempotencyMiddleware
from app.core.logging import configure_logging
from app.core.middleware import RequestIdMiddleware
from app.core.openapi import build_openapi
from app.core.redis import get_redis

log = logging.getLogger("kleim")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    wiring.register_handlers()
    yield


def create_app() -> FastAPI:
    configure_logging()
    if settings.sentry_dsn:
        import sentry_sdk

        sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.app_env, traces_sample_rate=0.1)

    app = FastAPI(
        title="Kleim API",
        version="1.0.0",
        docs_url="/docs",
        description="Kleim fashion delivery and discovery platform. Money is integer UGX; times are UTC.",
        lifespan=lifespan,
        generate_unique_id_function=lambda route: route.name,
    )
    install_error_handlers(app)
    app.add_middleware(IdempotencyMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["x-request-id", "retry-after"],
    )
    app.add_middleware(RequestIdMiddleware)

    @app.get("/health/live", tags=["Health"])
    def health_live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["Health"], response_model=None)
    async def health_ready() -> dict[str, str] | JSONResponse:
        checks: dict[str, str] = {}
        try:
            async with sessionmaker()() as session:
                await session.execute(text("SELECT 1"))
            checks["database"] = "ok"
        except Exception:
            checks["database"] = "unavailable"
        try:
            await get_redis().ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "unavailable"
        if all(v == "ok" for v in checks.values()):
            return {"status": "ok", **checks}
        return JSONResponse({"status": "unavailable", **checks}, status_code=503)

    app.include_router(api_router, prefix="/api/v1")

    if not settings.cloudinary_url:
        upload_root = Path(settings.upload_dir)
        upload_root.mkdir(parents=True, exist_ok=True)
        app.mount("/uploads", StaticFiles(directory=upload_root), name="uploads")

    app.openapi = lambda: build_openapi(app)  # type: ignore[method-assign]
    wiring.register_handlers()
    return app


app = create_app()
