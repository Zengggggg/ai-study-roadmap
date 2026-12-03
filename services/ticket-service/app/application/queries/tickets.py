from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import TicketModel
from app.infrastructure.repositories.tickets import TicketRepository


async def list_tickets(session: AsyncSession, tenant_id: UUID) -> list[TicketModel]:
    return await TicketRepository(session).list(tenant_id)
