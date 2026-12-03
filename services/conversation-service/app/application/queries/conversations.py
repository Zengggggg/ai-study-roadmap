from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import RunEventModel
from app.infrastructure.repositories.conversations import ConversationRepository


async def get_run(session: AsyncSession, tenant_id: UUID, run_id: UUID):
    return await ConversationRepository(session).run(tenant_id, run_id)


async def events_after(session: AsyncSession, run_id: UUID, sequence: int):
    return list(
        await session.scalars(
            select(RunEventModel)
            .where(RunEventModel.run_id == run_id, RunEventModel.sequence > sequence)
            .order_by(RunEventModel.sequence)
        )
    )
