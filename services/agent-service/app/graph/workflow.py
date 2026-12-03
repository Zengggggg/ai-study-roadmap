from langgraph.graph import END, START, StateGraph

from app.graph.router import classify, route_name
from app.graph.state import AgentState
from app.graph.subgraphs import booking, faq, it_advisor, ticket


def build_workflow(checkpointer=None):
    graph = StateGraph(AgentState)
    graph.add_node("router", classify)
    graph.add_node("ticket", ticket.run)
    graph.add_node("booking", booking.run)
    graph.add_node("faq", faq.run)
    graph.add_node("it_advisor", it_advisor.run)
    graph.add_edge(START, "router")
    graph.add_conditional_edges(
        "router", route_name, {name: name for name in ("ticket", "booking", "faq", "it_advisor")}
    )
    for name in ("ticket", "booking", "faq", "it_advisor"):
        graph.add_edge(name, END)
    return graph.compile(checkpointer=checkpointer)


workflow = build_workflow()
