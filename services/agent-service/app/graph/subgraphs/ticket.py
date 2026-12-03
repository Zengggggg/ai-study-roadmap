from app.graph.state import AgentState


async def run(state: AgentState) -> AgentState:
    return {
        **state,
        "reply": "Yêu cầu tạo ticket cần bạn phê duyệt.",
        "action": {
            "type": "ticket.create.requested",
            "title": "Support request",
            "description": state["content"],
        },
    }
