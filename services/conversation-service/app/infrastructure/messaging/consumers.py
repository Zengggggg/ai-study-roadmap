import json
from uuid import UUID

from aio_pika import IncomingMessage
from assistant_contracts import MessageEnvelope

from app.infrastructure.db.models import ApprovalModel, MessageModel
from app.infrastructure.db.session import database
from app.infrastructure.messaging.inbox import claim
from app.infrastructure.repositories.conversations import ConversationRepository


async def handle(message: IncomingMessage) -> None:
    async with message.process(requeue=True):
        envelope = MessageEnvelope.model_validate(json.loads(message.body))
        if envelope.producer != "agent-service":
            return
        async with database.session() as session:
            if not await claim(session, envelope.message_id):
                return
            run = await ConversationRepository(session).run(
                envelope.tenant_id, UUID(envelope.correlation_id)
            )
            if not run:
                return
            run.status = envelope.payload.get("status", envelope.type.removeprefix("agent.run."))
            event_type = envelope.type
            event_payload = envelope.payload
            if envelope.type == "agent.run.completed" and envelope.payload.get("reply"):
                event_type = "done"
                session.add(
                    MessageModel(
                        conversation_id=run.conversation_id,
                        role="assistant",
                        content=envelope.payload["reply"],
                    )
                )
            if envelope.type == "agent.approval.requested":
                run.status = "waiting_approval"
                event_type = "done"
                event_payload = {
                    **envelope.payload,
                    "reply": envelope.payload.get("reply", "Vui lòng xác nhận thao tác."),
                    "approval": {**envelope.payload, "run_id": str(run.id)},
                }
                session.add(
                    ApprovalModel(
                        id=UUID(envelope.payload["approval_id"]),
                        run_id=run.id,
                        tenant_id=run.tenant_id,
                        payload=envelope.payload,
                    )
                )
            if envelope.type == "agent.run.failed":
                event_type = "error"
                event_payload = {**envelope.payload, "detail": "Không thể xử lý yêu cầu."}
            run.result = event_payload
            await ConversationRepository(session).append_event(run.id, event_type, event_payload)
