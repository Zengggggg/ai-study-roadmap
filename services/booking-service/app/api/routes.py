from datetime import UTC, datetime
from uuid import UUID

from assistant_platform import RequestContext
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_context, get_session
from app.api.schemas import BookingCreate, BookingResponse
from app.application.commands.bookings import BookingCommands
from app.application.queries.bookings import list_bookings
from app.core.config import get_settings
from app.core.exceptions import BookingConflictError
from app.infrastructure.calendar.google import create_event, delete_event

router = APIRouter(prefix="/api/v1/bookings", tags=["bookings"])


@router.get("", response_model=list[BookingResponse])
async def list_all(
    context: RequestContext = Depends(get_context), session: AsyncSession = Depends(get_session)
):
    return await list_bookings(session, context.tenant_id)


@router.get("/availability")
async def availability(resource_id: str, context: RequestContext = Depends(get_context)):
    return {"resource_id": resource_id, "checked_at": datetime.now(UTC), "available": True}


@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
async def create(
    body: BookingCreate,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    try:
        data = body.model_dump(exclude={"sync_calendar"})
        booking = await BookingCommands(session, get_settings().service_name).create(
            tenant_id=context.tenant_id,
            actor_id=context.actor_id,
            correlation_id=context.request_id,
            **data,
        )
        if body.sync_calendar:
            event = await create_event(
                context.actor_id,
                title=f"Booking: {body.resource_id}",
                description=body.notes,
                starts_at=body.starts_at,
                ends_at=body.ends_at,
            )
            if event:
                booking.calendar_provider = "google"
                booking.calendar_event_id = event.get("id")
                booking.calendar_event_url = event.get("htmlLink")
        return booking
    except BookingConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/{booking_id}/cancel", response_model=BookingResponse)
async def cancel(
    booking_id: UUID,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    try:
        booking = await BookingCommands(session, get_settings().service_name).cancel(
            context.tenant_id, context.actor_id, booking_id
        )
        if booking.calendar_event_id:
            await delete_event(context.actor_id, booking.calendar_event_id)
        return booking
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
