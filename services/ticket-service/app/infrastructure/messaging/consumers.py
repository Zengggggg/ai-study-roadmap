import json

from aio_pika import IncomingMessage
from assistant_contracts import MessageEnvelope

from app.application.commands.tickets import TicketCommands
from app.core.config import get_settings
from app.infrastructure.db.session import database
from app.infrastructure.messaging.inbox import claim


async def handle(message: IncomingMessage) -> None:
    async with message.process(requeue=True):
        envelope = MessageEnvelope.model_validate(json.loads(message.body))
        if envelope.producer != "agent-service" or envelope.type != "ticket.create.requested":
            return
        async with database.session() as session:
            if not await claim(session, envelope.message_id):
                return
            payload = envelope.payload
            await TicketCommands(session, get_settings().service_name).create(
                tenant_id=envelope.tenant_id,
                actor_id=envelope.actor_id,
                title=str(payload.get("title", "Support request")),
                description=str(payload.get("description", "")),
                idempotency_key=str(payload.get("command_id", envelope.message_id)),
                correlation_id=envelope.correlation_id,
            )
