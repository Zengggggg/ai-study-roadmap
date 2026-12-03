import asyncio
from collections.abc import Awaitable, Callable

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, IncomingMessage, Message


class RabbitPublisher:
    def __init__(self, url: str) -> None:
        self.url = url

    async def publish(self, exchange: str, routing_key: str, body: bytes) -> None:
        connection = await aio_pika.connect_robust(self.url)
        async with connection:
            channel = await connection.channel(publisher_confirms=True)
            exchange_type = (
                ExchangeType.DIRECT
                if exchange == "app.commands"
                else ExchangeType.TOPIC
            )
            target = await channel.declare_exchange(
                exchange, exchange_type, durable=True
            )
            await target.publish(
                Message(body=body, delivery_mode=DeliveryMode.PERSISTENT),
                routing_key=routing_key,
            )


async def consume_queue(
    url: str,
    queue_name: str,
    handler: Callable[[IncomingMessage], Awaitable[None]],
    prefetch: int = 16,
) -> None:
    while True:
        try:
            connection = await aio_pika.connect_robust(url)
            async with connection:
                channel = await connection.channel()
                await channel.set_qos(prefetch_count=prefetch)
                # Queue topology (including DLX/TTL arguments) is provisioned by
                # RabbitMQ definitions. A passive declaration verifies that the
                # queue exists without redeclaring it with incompatible defaults.
                queue = await channel.declare_queue(queue_name, passive=True)
                await queue.consume(handler)
                await asyncio.Future()
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - reconnect on transport and broker failures
            await asyncio.sleep(3)
