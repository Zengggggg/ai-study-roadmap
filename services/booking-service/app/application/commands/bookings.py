from uuid import UUID

from assistant_contracts import MessageEnvelope
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import BookingConflictError
from app.domain.events import BOOKING_CANCELLED, BOOKING_CREATED
from app.domain.policies import valid_interval
from app.infrastructure.db.models import BookingModel, OutboxMessage
from app.infrastructure.repositories.bookings import BookingRepository


class BookingCommands:
    def __init__(self, session: AsyncSession, service_name: str) -> None:
        self.session = session
        self.repository = BookingRepository(session)
        self.service_name = service_name

    async def create(
        self, *, tenant_id: UUID, actor_id: UUID, correlation_id: str, **data
    ) -> BookingModel:
        if not valid_interval(data["starts_at"], data["ends_at"]):
            raise BookingConflictError("invalid booking interval")
        if await self.repository.has_conflict(
            tenant_id, data["resource_id"], data["starts_at"], data["ends_at"]
        ):
            raise BookingConflictError("resource is already booked for this interval")
        booking = BookingModel(tenant_id=tenant_id, requester_id=actor_id, **data)
        self.session.add(booking)
        try:
            await self.session.flush()
        except IntegrityError as exc:
            raise BookingConflictError("resource is already booked for this interval") from exc
        self._event(BOOKING_CREATED, tenant_id, actor_id, correlation_id, booking)
        return booking

    async def cancel(self, tenant_id: UUID, actor_id: UUID, booking_id: UUID) -> BookingModel:
        booking = await self.repository.get(tenant_id, booking_id)
        if not booking:
            raise LookupError("booking not found")
        booking.status = "cancelled"
        self._event(BOOKING_CANCELLED, tenant_id, actor_id, str(booking.id), booking)
        return booking

    def _event(
        self,
        event_type: str,
        tenant_id: UUID,
        actor_id: UUID,
        correlation_id: str,
        booking: BookingModel,
    ) -> None:
        envelope = MessageEnvelope(
            type=event_type,
            producer=self.service_name,
            correlation_id=correlation_id,
            tenant_id=tenant_id,
            actor_id=actor_id,
            payload={"booking_id": str(booking.id), "status": booking.status},
        )
        self.session.add(
            OutboxMessage(routing_key=event_type, payload=envelope.model_dump(mode="json"))
        )
