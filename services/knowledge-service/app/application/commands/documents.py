from uuid import UUID

from assistant_contracts import MessageEnvelope
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.events import INGEST_REQUESTED
from app.infrastructure.db.models import DocumentModel, OutboxMessage


async def queue_document(
    session: AsyncSession,
    tenant_id: UUID,
    actor_id: UUID,
    filename: str,
    content_type: str,
    content: str,
    object_key: str | None = None,
    document_version: str | None = None,
):
    document = DocumentModel(
        tenant_id=tenant_id,
        filename=filename,
        content_type=content_type,
        content=content,
        object_key=object_key,
        document_version=document_version,
    )
    session.add(document)
    await session.flush()
    envelope = MessageEnvelope(
        type=INGEST_REQUESTED,
        producer="knowledge-service",
        correlation_id=str(document.id),
        tenant_id=tenant_id,
        actor_id=actor_id,
        payload={"document_id": str(document.id)},
    )
    session.add(
        OutboxMessage(
            exchange="app.commands",
            routing_key=INGEST_REQUESTED,
            payload=envelope.model_dump(mode="json"),
        )
    )
    return document
