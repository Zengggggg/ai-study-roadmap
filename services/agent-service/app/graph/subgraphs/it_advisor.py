import httpx

from app.graph.state import AgentState
from app.llm.client import answer
from app.tools.search_client import web_search


async def run(state: AgentState) -> AgentState:
    try:
        references = await web_search(state["content"])
    except httpx.HTTPError:
        references = []
    evidence = "\n".join(
        f"[{index}] {item.get('title')}: {item.get('content')}"
        for index, item in enumerate(references, 1)
    )
    reply = await answer(
        "Bạn là IT Advisor. Đưa ra hướng dẫn an toàn, ngắn gọn bằng tiếng Việt cho yêu cầu: "
        + state["content"]
        + (f"\nNguồn tham khảo:\n{evidence}" if evidence else ""),
        fallback="Mình có thể cùng bạn phân tích yêu cầu, ràng buộc và phương án kiến trúc IT.",
    )
    return {
        **state,
        "reply": reply,
        "action": None,
        "sources": references,
    }
