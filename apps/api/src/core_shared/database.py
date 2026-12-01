import os
import time
import uuid
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from core_shared.config import get_settings


class Base(DeclarativeBase):
    """Base ORM class cho toàn bộ các module trong Modular Monolith."""


def generate_uuid7() -> uuid.UUID:
    """Sinh UUIDv7 (time-ordered) theo RFC 9562 để tối ưu B-Tree Index PostgreSQL."""
    timestamp_ms = int(time.time() * 1000) & ((1 << 48) - 1)
    rand_bytes = os.urandom(10)
    rand_a = int.from_bytes(rand_bytes[:2], "big") & 0x0FFF
    rand_b = int.from_bytes(rand_bytes[2:], "big") & 0x3FFFFFFFFFFFFFFF

    value = (timestamp_ms << 80) | (0x7 << 76) | (rand_a << 64) | (0x2 << 62) | rand_b
    return uuid.UUID(int=value)


def create_engine_and_sessionmaker(
    database_url: str | None = None,
) -> tuple[AsyncEngine, async_sessionmaker[AsyncSession]]:
    settings = get_settings()
    url = database_url or settings.database_url
    is_sqlite = url.startswith("sqlite")
    engine_kwargs: dict[str, object] = {"echo": False, "pool_pre_ping": not is_sqlite}
    if not is_sqlite:
        engine_kwargs["pool_size"] = settings.db_pool_size
        engine_kwargs["max_overflow"] = settings.db_max_overflow

    engine = create_async_engine(url, **engine_kwargs)
    session_factory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return engine, session_factory


_engine, _session_factory = create_engine_and_sessionmaker()
_override_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return _override_session_factory or _session_factory


def set_session_factory_override(factory: async_sessionmaker[AsyncSession] | None) -> None:
    global _override_session_factory
    _override_session_factory = factory


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Dependency cung cấp AsyncSession cho từng HTTP request."""
    async with get_session_factory()() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
