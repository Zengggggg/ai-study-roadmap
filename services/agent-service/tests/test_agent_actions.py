import asyncio
import json
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

from assistant_contracts import MessageEnvelope

from app.application.commands.runs import complete_action, execute, resume
from app.graph.workflow import workflow


def request(content: str) -> MessageEnvelope:
    run_id = str(uuid4())
    return MessageEnvelope(
        type="agent.run.requested",
        producer="conversation-service",
        tenant_id=uuid4(),
        actor_id=uuid4(),
        correlation_id=run_id,
        payload={"run_id": run_id, "content": content},
    )


def test_ticket_form_approval_and_created_result() -> None:
    session = Mock(merge=AsyncMock(), get=AsyncMock())
    asyncio.run(execute(session, request("Tôi muốn tạo một ticket hỗ trợ."), workflow))
    result = session.add.call_args.args[0].payload["payload"]
    assert result["agent"] == "ticket"
    assert result["question_action"] == "create_ticket"
    assert [field["id"] for field in result["questions"]] == ["title", "description"]

    submission = request(
        json.dumps(
            {
                "action": "create_ticket",
                "title": "Lỗi VPN",
                "description": "VPN báo lỗi khi kết nối.",
            }
        )
    )
    asyncio.run(execute(session, submission, workflow))
    approval = session.add.call_args.args[0].payload["payload"]
    assert approval["status"] == "waiting_approval"
    assert approval["summary"][0]["value"] == "Lỗi VPN"
    assert approval["summary"][1]["value"] == "VPN báo lỗi khi kết nối."
    execution = session.merge.await_args.args[0]
    session.get.return_value = execution

    decision = submission.model_copy(
        update={
            "type": "agent.resume.requested",
            "payload": {
                "run_id": submission.correlation_id,
                "approval_id": approval["approval_id"],
                "decision": "approved",
            },
        }
    )
    asyncio.run(resume(session, decision))
    assert session.add.call_args.args[0].routing_key == "ticket.create.requested"
    assert execution.status == "waiting_tool"

    ticket_id = str(uuid4())
    created = submission.model_copy(
        update={
            "type": "ticket.created",
            "producer": "ticket-service",
            "payload": {"ticket_id": ticket_id, "status": "open"},
        }
    )
    asyncio.run(complete_action(session, created))
    result = session.add.call_args.args[0].payload["payload"]
    assert result["agent"] == "ticket"
    assert result["actions"][0]["id"] == ticket_id
    assert ticket_id in result["reply"]
    assert execution.status == "completed"
    session.add.reset_mock()
    asyncio.run(complete_action(session, created))
    session.add.assert_not_called()


def test_booking_requires_details_and_can_return_rejection() -> None:
    session = Mock(merge=AsyncMock(), get=AsyncMock())
    asyncio.run(execute(session, request("Tôi muốn đặt phòng họp."), workflow))
    result = session.add.call_args.args[0].payload["payload"]
    assert result["question_action"] == "create_booking"

    start = datetime.now(UTC) + timedelta(days=1)
    submission = request(
        json.dumps(
            {
                "action": "create_booking",
                "resource_id": "P-01",
                "time": start.isoformat(),
                "duration_minutes": "45",
            }
        )
    )
    asyncio.run(execute(session, submission, workflow))
    approval = session.add.call_args.args[0].payload["payload"]
    assert approval["summary"][0]["value"] == "P-01"
    assert datetime.fromisoformat(approval["action"]["ends_at"]) == start + timedelta(minutes=45)

    execution = session.merge.await_args.args[0]
    execution.status = "waiting_tool"
    session.get.return_value = execution
    rejected = submission.model_copy(
        update={
            "type": "booking.create.rejected",
            "producer": "booking-service",
            "payload": {"status": "rejected"},
        }
    )
    asyncio.run(complete_action(session, rejected))
    result = session.add.call_args.args[0].payload["payload"]
    assert result["agent"] == "booking"
    assert result["actions"] == []
    assert "Không thể đặt phòng" in result["reply"]


def test_faq_distinguishes_empty_knowledge_from_no_match(monkeypatch) -> None:
    state = {"content": "Chính sách bảo vệ dữ liệu là gì?"}
    from app.graph.subgraphs import faq

    async def run_search(has_documents: bool):
        monkeypatch.setattr(faq, "get_settings", lambda: Mock(internal_service_token="test"))
        monkeypatch.setattr(
            faq,
            "search",
            AsyncMock(return_value={"chunks": [], "has_indexed_documents": has_documents}),
        )
        return await faq.run(
            {**state, "tenant_id": "test", "actor_id": "test", "request_id": "test"}
        )

    assert "chưa có tài liệu đã lập chỉ mục" in asyncio.run(run_search(False))["reply"]
    assert "chưa tìm thấy thông tin phù hợp" in asyncio.run(run_search(True))["reply"]
