from uuid import UUID

from assistant_contracts import MessageEnvelope
from sqlalchemy.ext.asyncio import AsyncSession

from app.approvals.service import create_intent
from app.graph.checkpoints import thread_config
from app.guardrails.input import validate
from app.infrastructure.db.models import ExecutionModel, OutboxMessage

ACTION_RESULTS = {
    "ticket": ("ticket_id", "Đã tạo ticket", "Không thể tạo ticket. Vui lòng thử lại."),
    "booking": ("booking_id", "Đã đặt phòng", "Không thể đặt phòng. Vui lòng chọn khung giờ khác."),
}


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
            {
                **intent,
                "run_id": str(run_id),
                "status": execution.status,
                "agent": state["route"],
                "reply": state["reply"],
            },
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
                "questions": state.get("questions", []),
                "question_action": state.get("question_action"),
            },
        )
    await session.merge(execution)


async def resume(session: AsyncSession, envelope: MessageEnvelope) -> None:
    run_id = UUID(envelope.payload["run_id"])
    execution = await session.get(ExecutionModel, run_id, with_for_update=True)
    if (
        not execution
        or execution.status != "waiting_approval"
        or execution.tenant_id != envelope.tenant_id
        or execution.actor_id != envelope.actor_id
        or execution.state["approval"]["approval_id"] != envelope.payload["approval_id"]
    ):
        return
    if envelope.payload["decision"] != "approved":
        execution.status = "completed"
        emit(
            session,
            envelope,
            "agent.run.completed",
            {
                "run_id": str(run_id),
                "status": "completed",
                "agent": execution.state["route"],
                "reply": "Đã hủy yêu cầu.",
            },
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


async def complete_action(session: AsyncSession, envelope: MessageEnvelope) -> None:
    agent, _, event = envelope.type.partition(".")
    if envelope.producer != f"{agent}-service":
        return
    execution = await session.get(
        ExecutionModel, UUID(envelope.correlation_id), with_for_update=True
    )
    if (
        not execution
        or execution.status != "waiting_tool"
        or execution.tenant_id != envelope.tenant_id
        or execution.actor_id != envelope.actor_id
        or execution.state.get("route") != agent
    ):
        return

    id_key, success, failure = ACTION_RESULTS[agent]
    result_id = envelope.payload.get(id_key) if event == "created" else None
    execution.status = "completed"
    emit(
        session,
        envelope,
        "agent.run.completed",
        {
            "run_id": envelope.correlation_id,
            "status": "completed",
            "agent": agent,
            "reply": f"{success}. Mã: {result_id}." if result_id else failure,
            "actions": [{"type": envelope.type, "id": result_id, "label": success}]
            if result_id
            else [],
            "tool_result": envelope.payload,
        },
    )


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
