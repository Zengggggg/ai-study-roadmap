from collections.abc import AsyncIterator

from assistant_platform import RequestContext, require_internal_context
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.infrastructure.cache import RedisJsonCache, get_cache
from app.infrastructure.db.session import database


async def get_session() -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


def get_context(request: Request) -> RequestContext:
    return require_internal_context(request, get_settings().internal_service_token)


def get_search_cache() -> RedisJsonCache:
    return get_cache()
