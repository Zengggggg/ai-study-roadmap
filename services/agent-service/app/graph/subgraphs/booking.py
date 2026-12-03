from datetime import UTC, datetime, timedelta

from app.graph.state import AgentState


async def run(state: AgentState) -> AgentState:
    start = datetime.now(UTC) + timedelta(days=1)
    return {
        **state,
        "reply": "Yêu cầu đặt lịch cần bạn phê duyệt.",
        "action": {
            "type": "booking.create.requested",
            "resource_id": "default",
            "starts_at": start.isoformat(),
            "ends_at": (start + timedelta(minutes=30)).isoformat(),
            "notes": state["content"],
        },
    }
