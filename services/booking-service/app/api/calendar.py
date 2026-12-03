from datetime import datetime
from uuid import UUID

from assistant_platform import RequestContext
from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.api.dependencies import get_context
from app.infrastructure.calendar.google import availability

router = APIRouter(prefix="/internal/v1/calendar", tags=["calendar"])


class AvailabilityRequest(BaseModel):
    starts_at: datetime
    ends_at: datetime
    user_id: UUID | None = None


@router.post("/availability")
async def check(body: AvailabilityRequest, context: RequestContext = Depends(get_context)) -> dict:
    user_id = body.user_id or context.actor_id
    result = await availability(user_id, body.starts_at, body.ends_at)
    return {"available": result, "calendar_connected": result is not None}
