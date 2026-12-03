from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class BookingCreate(BaseModel):
    resource_id: str = Field(min_length=1, max_length=200)
    starts_at: datetime
    ends_at: datetime
    notes: str = Field(default="", max_length=5000)
    sync_calendar: bool = True


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    tenant_id: UUID
    requester_id: UUID
    resource_id: str
    starts_at: datetime
    ends_at: datetime
    notes: str
    status: str
    created_at: datetime
    calendar_provider: str | None = None
    calendar_event_url: str | None = None
