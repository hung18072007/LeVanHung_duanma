from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from core_shared import models  # noqa: F401 - register Phase 0 core models
from core_shared.config import get_settings
from core_shared.database import Base
from modules.admin_panel import models as admin_models  # noqa: F401
from modules.analytics import models as analytics_models  # noqa: F401
from modules.ai_agents import models as ai_agent_models  # noqa: F401
from modules.ai_studio import models as ai_models  # noqa: F401
from modules.creator_economy import models as creator_models  # noqa: F401
from modules.discovery_search import models as discovery_search_models  # noqa: F401
from modules.media_pipeline import models as media_models  # noqa: F401
from modules.messaging import models as messaging_models  # noqa: F401
from modules.notifications import models as notif_models  # noqa: F401
from modules.privacy_security import models as privacy_security_models  # noqa: F401
from modules.recommendations import models as rec_models  # noqa: F401
from modules.social_feed import models as feed_models  # noqa: F401
from modules.studio import models as studio_models  # noqa: F401
from modules.trust_safety import models as trust_safety_models  # noqa: F401
from modules.users_auth import models as user_models  # noqa: F401

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def get_database_url() -> str:
    return get_settings().database_url


def run_migrations_offline() -> None:
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_database_url()
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    import asyncio

    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
