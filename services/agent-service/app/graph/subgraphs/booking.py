from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, BaseModel, Field, ValidationError, field_validator

from app.graph.state import AgentState


class BookingDetails(BaseModel, str_strip_whitespace=True):
    resource_id: str = Field(min_length=1, max_length=200)
    time: AwareDatetime
    duration_minutes: int = Field(default=30, gt=0, le=1440)

    @field_validator("time")
    @classmethod
    def validate_time(cls, value: datetime) -> datetime:
        if value <= datetime.now(UTC):
            raise ValueError("booking must start in the future")
        return value.astimezone(UTC)


async def run(state: AgentState) -> AgentState:
    form = state.get("form")
    try:
        details = BookingDetails.model_validate(form)
        end = details.time + timedelta(minutes=details.duration_minutes)
    except (ValidationError, OverflowError):
        return {
            **state,
            "reply": "Bạn cho mình biết phòng họp, ngày giờ bắt đầu và thời lượng."
            if form is None
            else "Vui lòng kiểm tra lại phòng, thời gian và thời lượng.",
            "question_action": "create_booking",
            "questions": [
                {
                    "id": "resource_id",
                    "label": "Tên hoặc mã phòng",
                    "required": True,
                    "max_length": 200,
                },
                {"id": "booking_date", "label": "Ngày", "type": "date", "required": True},
                {"id": "booking_time", "label": "Giờ bắt đầu", "type": "time", "required": True},
                {
                    "id": "duration_minutes",
                    "label": "Thời lượng (phút)",
                    "type": "number",
                    "required": True,
                    "min": 1,
                    "max": 1440,
                    "value": "30",
                },
            ],
        }
    return {
        **state,
        "reply": "Yêu cầu đặt lịch cần bạn phê duyệt.",
        "action": {
            "type": "booking.create.requested",
            "resource_id": details.resource_id,
            "starts_at": details.time.isoformat(),
            "ends_at": end.isoformat(),
            "notes": "",
        },
    }
