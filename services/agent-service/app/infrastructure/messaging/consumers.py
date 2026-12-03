import json

from aio_pika import IncomingMessage
from assistant_contracts import MessageEnvelope

from app.application.commands.runs import emit, execute, resume
from app.infrastructure.db.models import ExecutionModel
from app.infrastructure.db.session import database
from app.infrastructure.messaging.inbox import claim


async def handle(message: IncomingMessage, workflow) -> None:
    async with message.process(requeue=True):
        envelope = MessageEnvelope.model_validate(json.loads(message.body))
        async with database.session() as session:
            if not await claim(session, envelope.message_id):
                return
            if envelope.type == "agent.run.requested":
                await execute(session, envelope, workflow)
            elif envelope.type == "agent.resume.requested":
                await resume(session, envelope)
            elif envelope.type in {
                "ticket.created",
                "ticket.create.rejected",
                "booking.created",
                "booking.create.rejected",
            }:
                execution = await session.get(
                    ExecutionModel, __import__("uuid").UUID(envelope.correlation_id)
                )
                if execution:
                    execution.status = "completed"
                    emit(
                        session,
                        envelope,
                        "agent.run.completed",
                        {
                            "run_id": envelope.correlation_id,
                            "status": "completed",
                            "reply": "Tác vụ đã hoàn tất.",
                            "tool_result": envelope.payload,
                        },
                    )
