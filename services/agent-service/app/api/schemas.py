from uuid import UUID

from pydantic import BaseModel


class ExecutionResponse(BaseModel):
    id: UUID
    status: str
    state: dict
