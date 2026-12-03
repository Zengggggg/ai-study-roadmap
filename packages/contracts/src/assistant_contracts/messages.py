from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field


class MessageEnvelope(BaseModel):
    """Versioned integration contract shared by publishers and consumers."""

    message_id: UUID = Field(default_factory=uuid4)
    type: str
    schema_version: int = 1
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    producer: str
    correlation_id: str
    causation_id: str | None = None
    tenant_id: UUID
    actor_id: UUID
    traceparent: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
