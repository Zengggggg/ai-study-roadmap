from uuid import UUID

from assistant_contracts import MessageEnvelope
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConversationNotFoundError
from app.domain.events import AGENT_RESUME_REQUESTED, AGENT_RUN_REQUESTED
from app.infrastructure.db.models import (
    ApprovalModel,
    ConversationModel,
    MessageModel,
    OutboxMessage,
    RunModel,
)
from app.infrastructure.repositories.conversations import ConversationRepository


class ConversationCommands:
    def __init__(self, session: AsyncSession, service_name: str):
        self.session = session
        self.repository = ConversationRepository(session)
        self.service_name = service_name

    async def create(self, tenant_id: UUID, actor_id: UUID, title: str):
        item = ConversationModel(tenant_id=tenant_id, user_id=actor_id, title=title)
        self.session.add(item)
        await self.session.flush()
        return item

    async def send(self, tenant_id: UUID, actor_id: UUID, conversation_id: UUID, content: str):
        if not await self.repository.conversation(tenant_id, conversation_id):
            raise ConversationNotFoundError
        message = MessageModel(conversation_id=conversation_id, role="user", content=content)
        run = RunModel(conversation_id=conversation_id, tenant_id=tenant_id, user_id=actor_id)
        self.session.add_all([message, run])
        await self.session.flush()
        await self.repository.append_event(run.id, "run.queued", {"message_id": str(message.id)})
        self._command(
            AGENT_RUN_REQUESTED,
            tenant_id,
            actor_id,
            str(run.id),
            {
                "run_id": str(run.id),
                "conversation_id": str(conversation_id),
                "message_id": str(message.id),
                "content": content,
            },
        )
        return message, run

    async def decide(self, tenant_id: UUID, actor_id: UUID, approval_id: UUID, decision: str):
        own_runs = select(RunModel.id).where(
            RunModel.user_id == actor_id, RunModel.tenant_id == tenant_id
        )
        approval = await self.session.scalar(
            select(ApprovalModel)
            .where(
                ApprovalModel.id == approval_id,
                ApprovalModel.tenant_id == tenant_id,
                ApprovalModel.run_id.in_(own_runs),
            )
            .with_for_update()
        )
        if not approval:
            raise LookupError("approval not found")
        if approval.status != "pending":
            raise ValueError("approval already decided")
        approval.status = decision
        self._command(
            AGENT_RESUME_REQUESTED,
            tenant_id,
            actor_id,
            str(approval.run_id),
            {"run_id": str(approval.run_id), "approval_id": str(approval.id), "decision": decision},
        )
        return approval

    def _command(
        self, message_type: str, tenant_id: UUID, actor_id: UUID, correlation_id: str, payload: dict
    ):
        envelope = MessageEnvelope(
            type=message_type,
            producer=self.service_name,
            correlation_id=correlation_id,
            tenant_id=tenant_id,
            actor_id=actor_id,
            payload=payload,
        )
        self.session.add(
            OutboxMessage(routing_key=message_type, payload=envelope.model_dump(mode="json"))
        )
