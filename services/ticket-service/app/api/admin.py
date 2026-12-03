from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_context, get_session
from app.infrastructure.db.models import TicketModel

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class StatusUpdate(BaseModel):
    status: str


def admin_context(context=Depends(get_context)):
    if "admin" not in context.roles:
        raise HTTPException(403, "admin role required")
    return context


def payload(ticket: TicketModel) -> dict:
    status = {
        "open": "Pending",
        "in_progress": "Pending",
        "resolved": "Finished",
        "cancelled": "Canceled",
    }[ticket.status]
    return {
        "ticket_id": str(ticket.id),
        "user_id": str(ticket.requester_id),
        "email": None,
        "content": ticket.title,
        "description": ticket.description,
        "status": status,
        "time": ticket.created_at.isoformat(),
        "created_at": ticket.created_at.isoformat(),
        "updated_at": ticket.updated_at.isoformat(),
    }


@router.get("/tickets")
async def tickets(_=Depends(admin_context), session: AsyncSession = Depends(get_session)):
    rows = list(await session.scalars(select(TicketModel).order_by(TicketModel.created_at.desc())))
    return {"items": [payload(row) for row in rows], "total": len(rows)}


@router.get("/tickets/summary")
async def summary(_=Depends(admin_context), session: AsyncSession = Depends(get_session)):
    total = int(await session.scalar(select(func.count()).select_from(TicketModel)) or 0)
    pending = int(
        await session.scalar(
            select(func.count())
            .select_from(TicketModel)
            .where(TicketModel.status.in_(["open", "in_progress"]))
        )
        or 0
    )
    return {"tickets_total": total, "tickets_pending": pending}


@router.patch("/tickets/{ticket_id}/status")
async def update(
    ticket_id: str,
    body: StatusUpdate,
    _=Depends(admin_context),
    session: AsyncSession = Depends(get_session),
):
    ticket = await session.get(TicketModel, UUID(ticket_id))
    if not ticket:
        raise HTTPException(404, "ticket not found")
    mapping = {"Pending": "open", "Canceled": "cancelled", "Finished": "resolved"}
    if body.status not in mapping:
        raise HTTPException(422, "invalid status")
    ticket.status = mapping[body.status]
    return payload(ticket)
