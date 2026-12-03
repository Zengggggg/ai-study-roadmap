import json
from datetime import UTC, datetime

from aio_pika import IncomingMessage
from assistant_contracts import MessageEnvelope

from app.application.commands.bookings import BookingCommands
from app.core.config import get_settings
from app.core.exceptions import BookingConflictError
from app.domain.events import BOOKING_CREATE_REJECTED
from app.infrastructure.db.models import OutboxMessage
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
            service_name = get_settings().service_name
            try:
                starts_at = datetime.fromisoformat(payload["starts_at"])
                if starts_at.tzinfo is None or starts_at <= datetime.now(UTC):
                    raise BookingConflictError("booking must start in the future")
                async with session.begin_nested():
                    await BookingCommands(session, service_name).create(
                        tenant_id=envelope.tenant_id,
                        actor_id=envelope.actor_id,
                        correlation_id=envelope.correlation_id,
                        resource_id=str(payload["resource_id"]),
                        starts_at=starts_at,
                        ends_at=datetime.fromisoformat(payload["ends_at"]),
                        notes=str(payload.get("notes", "")),
                    )
            except BookingConflictError:
                rejected = MessageEnvelope(
                    type=BOOKING_CREATE_REJECTED,
                    producer=service_name,
                    correlation_id=envelope.correlation_id,
                    causation_id=str(envelope.message_id),
                    tenant_id=envelope.tenant_id,
                    actor_id=envelope.actor_id,
                    payload={"status": "rejected"},
                )
                session.add(
                    OutboxMessage(
                        routing_key=BOOKING_CREATE_REJECTED, payload=rejected.model_dump(mode="json")
                    )
                )
