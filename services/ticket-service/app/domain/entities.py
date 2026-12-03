from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class TicketStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"
    CANCELLED = "cancelled"


@dataclass(frozen=True, slots=True)
class Ticket:
    id: UUID
    tenant_id: UUID
    requester_id: UUID
    title: str
    description: str
    status: TicketStatus
    created_at: datetime
    updated_at: datetime
