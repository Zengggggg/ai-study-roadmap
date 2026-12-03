from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_context, get_session
from app.infrastructure.db.models import BookingModel

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class StatusUpdate(BaseModel):
    status: str


def admin_context(context=Depends(get_context)):
    if "admin" not in context.roles:
        raise HTTPException(403, "admin role required")
    return context


def payload(item: BookingModel) -> dict:
    status = {"confirmed": "Scheduled", "cancelled": "Canceled"}.get(item.status, "Finished")
    return {
        "booking_id": str(item.id),
        "user_id": str(item.requester_id),
        "reason": item.notes,
        "time": item.starts_at.isoformat(),
        "duration_minutes": int((item.ends_at - item.starts_at).total_seconds() // 60),
        "meeting_mode": item.resource_id,
        "status": status,
        "created_at": item.created_at.isoformat(),
        "updated_at": item.created_at.isoformat(),
    }


@router.get("/bookings")
async def bookings(_=Depends(admin_context), session: AsyncSession = Depends(get_session)):
    rows = list(await session.scalars(select(BookingModel).order_by(BookingModel.starts_at.desc())))
    return {"items": [payload(row) for row in rows], "total": len(rows)}


@router.get("/bookings/summary")
async def summary(_=Depends(admin_context), session: AsyncSession = Depends(get_session)):
    total = int(await session.scalar(select(func.count()).select_from(BookingModel)) or 0)
    scheduled = int(
        await session.scalar(
            select(func.count()).select_from(BookingModel).where(BookingModel.status == "confirmed")
        )
        or 0
    )
    return {"bookings_total": total, "bookings_scheduled": scheduled}


@router.patch("/bookings/{booking_id}/status")
async def update(
    booking_id: UUID,
    body: StatusUpdate,
    _=Depends(admin_context),
    session: AsyncSession = Depends(get_session),
):
    item = await session.get(BookingModel, booking_id)
    if not item:
        raise HTTPException(404, "booking not found")
    mapping = {"Scheduled": "confirmed", "Canceled": "cancelled", "Finished": "finished"}
    if body.status not in mapping:
        raise HTTPException(422, "invalid status")
    item.status = mapping[body.status]
    return payload(item)
