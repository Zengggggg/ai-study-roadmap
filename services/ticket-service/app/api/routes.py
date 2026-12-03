from uuid import UUID

from assistant_platform import RequestContext
from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_context, get_session
from app.api.schemas import TicketCreate, TicketResponse, TicketUpdate
from app.application.commands.tickets import TicketCommands
from app.application.queries.tickets import list_tickets
from app.core.config import get_settings
from app.core.exceptions import TicketConflictError, TicketNotFoundError

router = APIRouter(prefix="/api/v1/tickets", tags=["tickets"])


@router.get("", response_model=list[TicketResponse])
async def list_all(
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
) -> list[TicketResponse]:
    return [
        TicketResponse.model_validate(row) for row in await list_tickets(session, context.tenant_id)
    ]


@router.post("", response_model=TicketResponse, status_code=status.HTTP_201_CREATED)
async def create(
    body: TicketCreate,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
    idempotency_key: str | None = Header(default=None),
) -> TicketResponse:
    try:
        ticket = await TicketCommands(session, get_settings().service_name).create(
            tenant_id=context.tenant_id,
            actor_id=context.actor_id,
            title=body.title,
            description=body.description,
            idempotency_key=idempotency_key,
            correlation_id=context.request_id,
        )
    except TicketConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return TicketResponse.model_validate(ticket)


@router.patch("/{ticket_id}", response_model=TicketResponse)
async def update(
    ticket_id: UUID,
    body: TicketUpdate,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
) -> TicketResponse:
    try:
        ticket = await TicketCommands(session, get_settings().service_name).update_status(
            context.tenant_id, context.actor_id, ticket_id, body.status
        )
    except TicketNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "ticket not found") from exc
    except TicketConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return TicketResponse.model_validate(ticket)
