import asyncio
import os
from importlib import import_module

from alembic import context
from assistant_platform.db import async_database_url
from sqlalchemy import Connection, pool, text
from sqlalchemy.ext.asyncio import create_async_engine

config = context.config
metadata = import_module(config.get_main_option("models_module")).Base.metadata
unmanaged_tables = set(config.get_main_option("unmanaged_tables", "").split())
MIGRATION_LOCK_ID = 8_412_216_053


def include_name(name: str | None, type_: str, _parent_names: dict) -> bool:
    return type_ != "table" or name not in unmanaged_tables


def migrate(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=metadata,
        include_name=include_name,
        compare_server_default=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def migrate_online() -> None:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Set DATABASE_URL to the target PostgreSQL database before migrating"
        )

    engine = create_async_engine(async_database_url(url), poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.execute(
                text("SELECT pg_advisory_lock(:key)"), {"key": MIGRATION_LOCK_ID}
            )
            await connection.commit()
            await connection.run_sync(migrate)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    context.configure(
        dialect_name="postgresql", literal_binds=True, target_metadata=metadata
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    asyncio.run(migrate_online())
