from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.session import database


async def get_session() -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session
