from pydantic import BaseModel, Field, ValidationError

from app.graph.state import AgentState


class TicketDetails(BaseModel, str_strip_whitespace=True):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=10_000)


async def run(state: AgentState) -> AgentState:
    form = state.get("form")
    try:
        details = TicketDetails.model_validate(form)
    except ValidationError:
        return {
            **state,
            "reply": "Bạn điền tiêu đề và mô tả sự cố để mình chuẩn bị ticket."
            if form is None
            else "Vui lòng kiểm tra lại tiêu đề và mô tả sự cố.",
            "question_action": "create_ticket",
            "questions": [
                {"id": "title", "label": "Tiêu đề", "required": True, "max_length": 200},
                {
                    "id": "description",
                    "label": "Mô tả sự cố",
                    "type": "textarea",
                    "required": True,
                    "max_length": 10_000,
                },
            ],
        }
    return {
        **state,
        "reply": "Yêu cầu tạo ticket cần bạn phê duyệt.",
        "action": {"type": "ticket.create.requested", **details.model_dump()},
    }
