"""ARQ worker settings: background jobs and cron schedules.

Jobs live in ``app.workers.jobs``; each opens its own database session and calls module services.
"""

from __future__ import annotations

import asyncio
import sys
from typing import Any

from arq.connections import RedisSettings

from app import wiring
from app.core.config import settings
from app.core.logging import configure_logging
from app.workers import jobs

# psycopg's async mode cannot use the Proactor loop that Windows picks by default.
if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


async def startup(ctx: dict[str, Any]) -> None:
    configure_logging()
    wiring.register_handlers()


class WorkerSettings:
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    functions: list[Any] = jobs.FUNCTIONS
    cron_jobs: list[Any] = jobs.CRON_JOBS
    on_startup = startup
    max_tries = 5
    job_timeout = 120
