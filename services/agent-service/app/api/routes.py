from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_session
from app.application.queries.runs import get_execution

router = APIRouter(prefix="/internal/v1/agent", tags=["agent"])


@router.get("/executions/{run_id}")
async def execution(run_id: UUID, session: AsyncSession = Depends(get_session)):
    item = await get_execution(session, run_id)
    if not item:
        raise HTTPException(404, "execution not found")
    return {"id": item.id, "status": item.status, "state": item.state}
