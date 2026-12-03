from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import BookingModel
from app.infrastructure.repositories.bookings import BookingRepository


async def list_bookings(session: AsyncSession, tenant_id: UUID) -> list[BookingModel]:
    return await BookingRepository(session).list(tenant_id)
