import httpx

from app.core.config import get_settings
from app.graph.state import AgentState
from app.llm.client import answer
from app.tools.knowledge_client import search


async def run(state: AgentState) -> AgentState:
    settings = get_settings()
    try:
        result = await search(
            state["content"],
            {
                "x-internal-token": settings.internal_service_token,
                "x-tenant-id": state["tenant_id"],
                "x-actor-id": state["actor_id"],
                "x-request-id": state["request_id"],
            },
        )
    except httpx.HTTPError:
        return {
            **state,
            "reply": "Kho tri thức đang tạm thời không khả dụng. Vui lòng thử lại sau.",
            "action": None,
            "sources": [],
        }
    chunks = result.get("chunks", [])
    if not chunks:
        reply = (
            "Kho tri thức của bạn chưa có tài liệu đã lập chỉ mục. "
            "Cần nạp tài liệu chính sách đã được phê duyệt để tra cứu."
            if result.get("has_indexed_documents") is False
            else "Mình chưa tìm thấy thông tin phù hợp trong kho tri thức."
        )
    else:
        context = "\n\n".join(str(chunk.get("text", "")) for chunk in chunks[:4])
        reply = await answer(
            "Trả lời bằng tiếng Việt chỉ dựa trên ngữ cảnh. Dùng trích dẫn [1], [2] "
            f"tương ứng với từng đoạn.\n\nCâu hỏi: {state['content']}\n\nNgữ cảnh:\n{context}",
            fallback=f"Thông tin liên quan trong kho tri thức:\n\n{context}",
        )
    return {**state, "reply": reply, "action": None, "sources": chunks}
