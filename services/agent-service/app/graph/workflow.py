from langgraph.graph import END, START, StateGraph

from app.graph.router import classify, route_name
from app.graph.state import AgentState
from app.graph.subgraphs import booking, faq, it_advisor, ticket


def welcome(state: AgentState) -> AgentState:
    return {
        **state,
        "reply": (
            "Mình có thể tra cứu chính sách, hỗ trợ xử lý sự cố IT, tạo ticket "
            "và đặt phòng họp. Bạn cần hỗ trợ việc gì?"
        ),
    }


def build_workflow(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("router", classify)
    graph.add_node("ticket", ticket.run)
    graph.add_node("booking", booking.run)
    graph.add_node("faq", faq.run)
    graph.add_node("it_advisor", it_advisor.run)
    graph.add_node("primary", welcome)
    graph.add_edge(START, "router")
    routes = ("ticket", "booking", "faq", "it_advisor", "primary")
    graph.add_conditional_edges("router", route_name, {name: name for name in routes})
    for name in routes:
        graph.add_edge(name, END)
    return graph.compile(checkpointer=checkpointer)


workflow = build_workflow()
