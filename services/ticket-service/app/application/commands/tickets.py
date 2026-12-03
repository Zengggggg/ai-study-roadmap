import hashlib
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from assistant_contracts import MessageEnvelope
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import TicketConflictError, TicketNotFoundError
from app.domain.entities import TicketStatus
from app.domain.events import TICKET_CREATED, TICKET_UPDATED
from app.domain.policies import can_transition
from app.infrastructure.db.models import IdempotencyRecord, OutboxMessage, TicketModel
from app.infrastructure.repositories.tickets import TicketRepository


class TicketCommands:
    def __init__(self, session: AsyncSession, service_name: str) -> None:
        self.session = session
        self.repository = TicketRepository(session)
        self.service_name = service_name

    async def create(
        self,
        *,
        tenant_id: UUID,
        actor_id: UUID,
        title: str,
        description: str,
        idempotency_key: str | None,
        correlation_id: str,
    ) -> TicketModel:
        digest = hashlib.sha256(
            json.dumps({"title": title, "description": description}, sort_keys=True).encode()
        ).hexdigest()
        if idempotency_key:
            record = await self.session.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.tenant_id == tenant_id,
                    IdempotencyRecord.key == idempotency_key,
                )
            )
            if record:
                if record.request_hash != digest:
                    raise TicketConflictError("idempotency key was reused with another payload")
                existing = await self.repository.get(tenant_id, record.resource_id)
                if existing:
                    return existing

        ticket = await self.repository.add(
            TicketModel(
                id=uuid4(),
                tenant_id=tenant_id,
                requester_id=actor_id,
                title=title,
                description=description,
            )
        )
        if idempotency_key:
            self.session.add(
                IdempotencyRecord(
                    tenant_id=tenant_id,
                    key=idempotency_key,
                    request_hash=digest,
                    resource_id=ticket.id,
                )
            )
        await self._event(TICKET_CREATED, tenant_id, actor_id, correlation_id, ticket)
        return ticket

    async def update_status(
        self, tenant_id: UUID, actor_id: UUID, ticket_id: UUID, status: TicketStatus
    ) -> TicketModel:
        ticket = await self.repository.get(tenant_id, ticket_id)
        if not ticket:
            raise TicketNotFoundError
        if not can_transition(TicketStatus(ticket.status), status):
            raise TicketConflictError(f"cannot transition {ticket.status} to {status}")
        ticket.status = status.value
        ticket.updated_at = datetime.now(UTC)
        await self._event(TICKET_UPDATED, tenant_id, actor_id, str(ticket.id), ticket)
        return ticket

    async def _event(
        self,
        event_type: str,
        tenant_id: UUID,
        actor_id: UUID,
        correlation_id: str,
        ticket: TicketModel,
    ) -> None:
        envelope = MessageEnvelope(
            type=event_type,
            producer=self.service_name,
            correlation_id=correlation_id,
            tenant_id=tenant_id,
            actor_id=actor_id,
            payload={"ticket_id": str(ticket.id), "status": ticket.status},
        )
        self.session.add(
            OutboxMessage(
                message_id=envelope.message_id,
                routing_key=event_type,
                payload=envelope.model_dump(mode="json"),
            )
        )
