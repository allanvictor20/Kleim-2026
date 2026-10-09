"""Shared fixtures: fake adapters, controlled clock, PostGIS test database and an API client.

Tests marked ``@pytest.mark.db`` need PostgreSQL with PostGIS (DATABASE_URL). They are skipped
automatically when the database cannot be reached, so pure unit tests run anywhere.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import fakeredis
import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

if sys.platform == "win32":  # psycopg async needs the selector loop on Windows
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())  # type: ignore[attr-defined]

from app.core import clock, jobs  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.db import set_engine  # noqa: E402
from app.core.redis import set_redis  # noqa: E402
from app.integrations.maps import FakeMaps, set_maps  # noqa: E402
from app.integrations.push import FakePush, set_push  # noqa: E402
from app.integrations.sms import ConsoleSms, set_sms  # noqa: E402
from app.integrations.storage import LocalStorage, set_storage  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
KEEP_TABLES = {"alembic_version", "spatial_ref_sys", "fee_configs"}

_db_ok: bool | None = None


def _database_available() -> bool:
    global _db_ok
    if _db_ok is None:
        if os.environ.get("KLEIM_SKIP_DB") == "1":
            _db_ok = False
        else:
            import psycopg

            url = settings.database_url.replace("postgresql+psycopg://", "postgresql://")
            try:
                with psycopg.connect(url, connect_timeout=2):
                    _db_ok = True
            except Exception:
                _db_ok = False
    return _db_ok


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if _database_available():
        return
    skip = pytest.mark.skip(reason="PostgreSQL/PostGIS not reachable (runs in CI)")
    for item in items:
        if "db" in item.keywords:
            item.add_marker(skip)


# ---------------------------------------------------------------- fakes for every test


class Fakes:
    def __init__(self, tmp: Path) -> None:
        self.redis = fakeredis.FakeAsyncRedis(decode_responses=True)
        self.jobs = jobs.RecordingBackend()
        self.sms = ConsoleSms(mailpit=False)
        self.push = FakePush()
        self.maps = FakeMaps(None)
        self.storage = LocalStorage(str(tmp / "uploads"))


@pytest.fixture(autouse=True)
def fakes(tmp_path: Path) -> Iterator[Fakes]:
    f = Fakes(tmp_path)
    set_redis(f.redis)
    jobs.set_backend(f.jobs)
    set_sms(f.sms)
    set_push(f.push)
    set_maps(f.maps)
    set_storage(f.storage)
    clock.set_now(None)
    yield f
    clock.set_now(None)
    set_redis(None)
    set_sms(None)
    set_push(None)
    set_maps(None)
    set_storage(None)


# ---------------------------------------------------------------- database


@pytest.fixture(scope="session")
def migrated() -> bool:
    if not _database_available():
        pytest.skip("PostgreSQL/PostGIS not reachable")
    from alembic.config import Config

    from alembic import command

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")
    return True


@pytest.fixture(scope="session")
async def engine(migrated: bool) -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(settings.database_url, poolclass=NullPool)
    set_engine(eng)
    yield eng
    await eng.dispose()


async def _truncate(eng: AsyncEngine) -> None:
    async with eng.begin() as conn:
        rows = await conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        tables = [r[0] for r in rows if r[0] not in KEEP_TABLES]
        if tables:
            await conn.execute(text(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE"))
        await conn.execute(text("DELETE FROM fee_configs WHERE effective_from > '2000-01-01T00:00:00Z'"))


@pytest.fixture
async def db(engine: AsyncEngine) -> AsyncIterator[AsyncEngine]:
    """Real commits (needed for concurrency tests); every table is emptied afterwards."""
    yield engine
    await _truncate(engine)


@pytest.fixture
async def session(db: AsyncEngine) -> AsyncIterator[AsyncSession]:
    async with AsyncSession(db, expire_on_commit=False) as s:
        yield s


@pytest.fixture
async def client(db: AsyncEngine) -> AsyncIterator[httpx.AsyncClient]:
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
async def api() -> AsyncIterator[httpx.AsyncClient]:
    """API client for tests that do not touch the database."""
    from app.main import app

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
