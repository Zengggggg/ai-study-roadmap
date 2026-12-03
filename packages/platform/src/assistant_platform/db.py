from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import MetaData
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def async_database_url(url: str) -> URL:
    parsed = make_url(url)
    if parsed.drivername in {"postgresql", "postgresql+psycopg"}:
        parsed = parsed.set(drivername="postgresql+asyncpg")
    if parsed.drivername == "postgresql+asyncpg" and "sslmode" in parsed.query:
        ssl = parsed.query.get("ssl", parsed.query["sslmode"])
        parsed = parsed.difference_update_query(["sslmode"]).update_query_dict(
            {"ssl": ssl}
        )
    return parsed


class Database:
    def __init__(self, url: str) -> None:
        self.engine = create_async_engine(async_database_url(url), pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def create_development_schema(self, metadata: MetaData, app_env: str) -> None:
        if app_env in {"development", "test"}:
            async with self.engine.begin() as connection:
                await connection.run_sync(metadata.create_all)

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessions() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise
