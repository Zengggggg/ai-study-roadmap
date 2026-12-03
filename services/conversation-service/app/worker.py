import asyncio

from assistant_platform import consume_queue

from app.core.config import get_settings
from app.infrastructure.messaging.consumers import handle


async def run():
    settings = get_settings()
    await consume_queue(
        settings.rabbitmq_url, "conversation.agent-events.q", handle, settings.rabbitmq_prefetch
    )


if __name__ == "__main__":
    asyncio.run(run())
