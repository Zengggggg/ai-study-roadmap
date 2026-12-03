from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str = Field(default="New conversation", max_length=200)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=50_000)


class DecisionCreate(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    created_at: datetime


class RunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    conversation_id: UUID
    status: str
    result: dict | None
    created_at: datetime
