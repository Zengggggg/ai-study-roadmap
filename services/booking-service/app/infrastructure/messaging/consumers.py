import json
from datetime import datetime

from aio_pika import IncomingMessage
from assistant_contracts import MessageEnvelope

from app.application.commands.bookings import BookingCommands
from app.core.config import get_settings
from app.infrastructure.db.session import database
from app.infrastructure.messaging.inbox import claim


async def handle(message: IncomingMessage) -> None:
    async with message.process(requeue=True):
        envelope = MessageEnvelope.model_validate(json.loads(message.body))
        if envelope.producer != "agent-service" or envelope.type != "booking.create.requested":
            return
        async with database.session() as session:
            if not await claim(session, envelope.message_id):
                return
            payload = envelope.payload
            await BookingCommands(session, get_settings().service_name).create(
                tenant_id=envelope.tenant_id,
                actor_id=envelope.actor_id,
                correlation_id=envelope.correlation_id,
                resource_id=str(payload["resource_id"]),
                starts_at=datetime.fromisoformat(payload["starts_at"]),
                ends_at=datetime.fromisoformat(payload["ends_at"]),
                notes=str(payload.get("notes", "")),
            )
