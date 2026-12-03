from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    content: str
    tenant_id: str
    actor_id: str
    request_id: str
    route: str
    reply: str
    action: dict[str, Any] | None
    sources: list[dict[str, Any]]
