from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    content: str
    tenant_id: str
    actor_id: str
    request_id: str
    route: str
    form: dict[str, Any]
    reply: str
    action: dict[str, Any] | None
    sources: list[dict[str, Any]]
    questions: list[dict[str, Any]]
    question_action: str
