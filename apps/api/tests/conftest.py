from collections.abc import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from core_shared import redis_client
from core_shared.database import (
    Base,
    create_engine_and_sessionmaker,
    get_db_session,
    set_session_factory_override,
)
from main import create_app
from modules.notifications.handlers import register_notification_handlers


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine, session_factory = create_engine_and_sessionmaker("sqlite+aiosqlite:///:memory:")
    set_session_factory_override(session_factory)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with session_factory() as session:
        yield session

    set_session_factory_override(None)
    await engine.dispose()


@pytest.fixture
async def client(
    db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[AsyncClient, None]:
    monkeypatch.setenv("APP_ENV", "test")
    from core_shared.config import get_settings

    get_settings.cache_clear()
    register_notification_handlers()
    fake_pipe = MagicMock()
    fake_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    fake_redis = AsyncMock()
    fake_redis.ping = AsyncMock(return_value=True)
    fake_redis.pipeline = MagicMock(return_value=fake_pipe)
    monkeypatch.setattr(redis_client, "_redis_pool", fake_redis)

    app = create_app()

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    app.dependency_overrides[get_db_session] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
