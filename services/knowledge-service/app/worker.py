import asyncio

from assistant_platform import consume_queue

from app.core.config import get_settings
from app.infrastructure.cache import get_cache
from app.infrastructure.messaging.consumers import handle


async def run():
    settings = get_settings()
    try:
        await consume_queue(
            settings.rabbitmq_url, "knowledge.ingest.q", handle, settings.rabbitmq_prefetch
        )
    finally:
        await get_cache().close()
        get_cache.cache_clear()


if __name__ == "__main__":
    asyncio.run(run())
