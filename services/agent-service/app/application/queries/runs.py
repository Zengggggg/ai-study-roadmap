from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import ExecutionModel


async def get_execution(session: AsyncSession, run_id: UUID):
    return await session.get(ExecutionModel, run_id)
