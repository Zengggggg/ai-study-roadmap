from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import ConversationModel, RunEventModel, RunModel


class ConversationRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def conversation(self, tenant_id: UUID, conversation_id: UUID):
        return await self.session.scalar(
            select(ConversationModel).where(
                ConversationModel.tenant_id == tenant_id, ConversationModel.id == conversation_id
            )
        )

    async def run(self, tenant_id: UUID, run_id: UUID):
        return await self.session.scalar(
            select(RunModel).where(RunModel.tenant_id == tenant_id, RunModel.id == run_id)
        )

    async def append_event(self, run_id: UUID, event_type: str, payload: dict):
        sequence = (
            await self.session.scalar(
                select(func.coalesce(func.max(RunEventModel.sequence), 0)).where(
                    RunEventModel.run_id == run_id
                )
            )
        ) + 1
        self.session.add(
            RunEventModel(run_id=run_id, sequence=sequence, event_type=event_type, payload=payload)
        )
