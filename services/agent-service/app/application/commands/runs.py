from uuid import UUID

from assistant_contracts import MessageEnvelope
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.service import create_intent
from app.graph.checkpoints import thread_config
from app.guardrails.input import validate
from app.infrastructure.db.models import ExecutionModel, OutboxMessage


async def execute(session: AsyncSession, envelope: MessageEnvelope, workflow) -> None:
    run_id = UUID(envelope.payload["run_id"])
    state = await workflow.ainvoke(
        {
            "content": validate(envelope.payload["content"]),
            "tenant_id": str(envelope.tenant_id),
            "actor_id": str(envelope.actor_id),
            "request_id": envelope.correlation_id,
        },
        config=thread_config(str(run_id)),
    )
    execution = ExecutionModel(
        id=run_id,
        tenant_id=envelope.tenant_id,
        actor_id=envelope.actor_id,
        status="completed",
        state=state,
    )
    if state.get("action"):
        intent = create_intent(state["action"])
        state["approval"] = intent
        execution.status = "waiting_approval"
        emit(
            session,
            envelope,
            "agent.approval.requested",
            {**intent, "run_id": str(run_id), "status": execution.status},
        )
    else:
        emit(
            session,
            envelope,
            "agent.run.completed",
            {
                "run_id": str(run_id),
                "status": "completed",
                "reply": state["reply"],
                "agent": state.get("route", "faq"),
                "references": state.get("sources", []),
                "actions": [],
            },
        )
    await session.merge(execution)


async def resume(session: AsyncSession, envelope: MessageEnvelope) -> None:
    run_id = UUID(envelope.payload["run_id"])
    execution = await session.get(ExecutionModel, run_id, with_for_update=True)
    if not execution or execution.status != "waiting_approval":
        return
    if envelope.payload["decision"] != "approved":
        execution.status = "completed"
        emit(
            session,
            envelope,
            "agent.run.completed",
            {"run_id": str(run_id), "status": "completed", "reply": "Yêu cầu đã bị từ chối."},
        )
        return
    action = dict(execution.state["action"])
    command_type = action.pop("type")
    action.update(
        {
            "run_id": str(run_id),
            "command_id": envelope.payload["approval_id"],
            "approval_id": envelope.payload["approval_id"],
        }
    )
    command = MessageEnvelope(
        type=command_type,
        producer="agent-service",
        correlation_id=str(run_id),
        causation_id=str(envelope.message_id),
        tenant_id=envelope.tenant_id,
        actor_id=envelope.actor_id,
        payload=action,
    )
    session.add(
        OutboxMessage(
            exchange="app.commands",
            routing_key=command_type,
            payload=command.model_dump(mode="json"),
        )
    )
    execution.status = "waiting_tool"


def emit(session: AsyncSession, source: MessageEnvelope, event_type: str, payload: dict) -> None:
    event = MessageEnvelope(
        type=event_type,
        producer="agent-service",
        correlation_id=source.correlation_id,
        causation_id=str(source.message_id),
        tenant_id=source.tenant_id,
        actor_id=source.actor_id,
        payload=payload,
    )
    session.add(
        OutboxMessage(
            exchange="app.events", routing_key=event_type, payload=event.model_dump(mode="json")
        )
    )
