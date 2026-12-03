import asyncio
import json
from datetime import UTC, datetime

from assistant_platform import RabbitPublisher
from sqlalchemy import select

from app.core.config import get_settings
from app.infrastructure.db.models import OutboxMessage
from app.infrastructure.db.session import database


async def run() -> None:
    publisher = RabbitPublisher(get_settings().rabbitmq_url)
    while True:
        async with database.session() as session:
            rows = list(
                await session.scalars(
                    select(OutboxMessage)
                    .where(OutboxMessage.published_at.is_(None))
                    .limit(50)
                    .with_for_update(skip_locked=True)
                )
            )
            for row in rows:
                await publisher.publish(
                    row.exchange, row.routing_key, json.dumps(row.payload).encode()
                )
                row.published_at = datetime.now(UTC)
        await asyncio.sleep(1 if rows else 3)


if __name__ == "__main__":
    asyncio.run(run())
