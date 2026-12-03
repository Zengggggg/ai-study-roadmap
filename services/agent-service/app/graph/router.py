from app.graph.state import AgentState


def classify(state: AgentState) -> AgentState:
    text = state["content"].lower()
    if any(word in text for word in ("ticket", "sự cố", "hỗ trợ kỹ thuật")):
        route = "ticket"
    elif any(word in text for word in ("booking", "đặt lịch", "cuộc hẹn")):
        route = "booking"
    elif any(word in text for word in ("it advisor", "tư vấn it", "kiến trúc")):
        route = "it_advisor"
    else:
        route = "faq"
    return {**state, "route": route}


def route_name(state: AgentState) -> str:
    return state["route"]
