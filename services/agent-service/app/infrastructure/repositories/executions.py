from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import ExecutionModel


class ExecutionRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def save(self, execution: ExecutionModel):
        await self.session.merge(execution)
