from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import TicketModel


class TicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, ticket: TicketModel) -> TicketModel:
        self.session.add(ticket)
        await self.session.flush()
        return ticket

    async def get(self, tenant_id: UUID, ticket_id: UUID) -> TicketModel | None:
        return await self.session.scalar(
            select(TicketModel).where(
                TicketModel.tenant_id == tenant_id, TicketModel.id == ticket_id
            )
        )

    async def list(self, tenant_id: UUID) -> list[TicketModel]:
        rows = await self.session.scalars(
            select(TicketModel)
            .where(TicketModel.tenant_id == tenant_id)
            .order_by(TicketModel.created_at.desc())
        )
        return list(rows)
