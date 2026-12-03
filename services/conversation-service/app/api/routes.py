import json
from uuid import UUID

from assistant_platform import RequestContext
from fastapi import APIRouter, Depends, Header, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_context, get_session
from app.api.schemas import (
    ConversationCreate,
    ConversationResponse,
    DecisionCreate,
    MessageCreate,
    RunResponse,
)
from app.application.commands.conversations import ConversationCommands
from app.application.queries.conversations import events_after, get_run
from app.core.config import get_settings
from app.core.exceptions import ConversationNotFoundError
from app.infrastructure.db.session import database

router = APIRouter(prefix="/api/v1", tags=["conversations"])


@router.post(
    "/conversations", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED
)
async def create(
    body: ConversationCreate,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    return await ConversationCommands(session, get_settings().service_name).create(
        context.tenant_id, context.actor_id, body.title
    )


@router.post("/conversations/{conversation_id}/messages", status_code=status.HTTP_202_ACCEPTED)
async def send(
    conversation_id: UUID,
    body: MessageCreate,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    try:
        message, run = await ConversationCommands(session, get_settings().service_name).send(
            context.tenant_id, context.actor_id, conversation_id, body.content
        )
    except ConversationNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "conversation not found") from exc
    return {"message_id": message.id, "run_id": run.id, "status": run.status}


@router.get("/runs/{run_id}", response_model=RunResponse)
async def run_snapshot(
    run_id: UUID,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    run = await get_run(session, context.tenant_id, run_id)
    if not run:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return run


@router.get("/runs/{run_id}/events")
async def stream(
    run_id: UUID,
    context: RequestContext = Depends(get_context),
    last_event_id: int = Header(default=0, alias="Last-Event-ID"),
):
    async with database.session() as session:
        if not await get_run(session, context.tenant_id, run_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")

    async def generate():
        cursor = last_event_id
        async with database.session() as session:
            rows = await events_after(session, run_id, cursor)
            for row in rows:
                cursor = row.sequence
                yield f"id: {row.sequence}\nevent: {row.event_type}\ndata: {json.dumps(row.payload)}\n\n"
        yield ": heartbeat\n\n"

    return StreamingResponse(generate(), media_type="text/event-stream")


@router.post("/approvals/{approval_id}/decision", status_code=status.HTTP_202_ACCEPTED)
async def decide(
    approval_id: UUID,
    body: DecisionCreate,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    try:
        approval = await ConversationCommands(session, get_settings().service_name).decide(
            context.tenant_id, context.actor_id, approval_id, body.decision
        )
    except LookupError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return {"approval_id": approval.id, "decision": approval.status}
