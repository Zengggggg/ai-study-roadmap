import httpx

from app.graph.router import normalize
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
    fallback = (
        "Bạn đang dùng hệ điều hành và ứng dụng VPN nào? Hãy thử mở một trang web để "
        "kiểm tra mạng, rồi kết nối lại bằng ứng dụng VPN công ty. Nếu vẫn lỗi, gửi "
        "tên ứng dụng và mã hoặc thông báo lỗi để mình hướng dẫn tiếp."
        if "vpn" in normalize(state["content"]).split()
        else "Bạn cho mình biết thiết bị, hệ điều hành và thông báo lỗi đang gặp."
    )
    reply = await answer(
        "Bạn là IT Advisor. Đưa ra hướng dẫn an toàn, ngắn gọn bằng tiếng Việt cho yêu cầu: "
        + state["content"]
        + (f"\nNguồn tham khảo:\n{evidence}" if evidence else ""),
        fallback=fallback,
    )
    return {
        **state,
        "reply": reply,
        "action": None,
        "sources": references,
    }
