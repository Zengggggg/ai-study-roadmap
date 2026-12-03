import asyncio
import hashlib
import json
from uuid import UUID

from aio_pika import IncomingMessage
from assistant_contracts import MessageEnvelope

from app.domain.events import KNOWLEDGE_UPDATED
from app.infrastructure.cache import get_cache
from app.infrastructure.db.models import DocumentModel, OutboxMessage
from app.infrastructure.db.session import database
from app.infrastructure.messaging.inbox import claim
from app.infrastructure.object_storage import get
from app.ingestion.chunks import split_pages
from app.parsers.documents import parse_document
from app.retrieval.qdrant import upsert


async def handle(message: IncomingMessage):
    tenant_cache_prefix: str | None = None
    async with message.process(requeue=True):
        envelope = MessageEnvelope.model_validate(json.loads(message.body))
        if (
            envelope.producer != "knowledge-service"
            or envelope.type != "knowledge.ingest.requested"
        ):
            return
        async with database.session() as session:
            if not await claim(session, envelope.message_id):
                return
            document = await session.get(DocumentModel, UUID(envelope.payload["document_id"]))
            if not document:
                return
            try:
                raw = (
                    await asyncio.to_thread(get, document.object_key)
                    if document.object_key
                    else document.content.encode()
                )
                version = document.document_version or hashlib.sha256(raw).hexdigest()
                pages = await asyncio.to_thread(parse_document, raw, document.content_type)
                chunks = split_pages(pages, document.filename, version)
                await asyncio.to_thread(upsert, chunks, str(document.tenant_id))
                document.content = "\n\n".join(chunk.text for chunk in chunks)
                document.document_version = version
                document.status = "ready"
                document.error = None
                tenant_cache_prefix = f"search:{document.tenant_id}:"
            except Exception as exc:  # noqa: BLE001 - persist ingestion failure for job API
                document.status = "failed"
                document.error = str(exc)[:2000]
            event = MessageEnvelope(
                type=KNOWLEDGE_UPDATED,
                producer="knowledge-service",
                correlation_id=envelope.correlation_id,
                causation_id=str(envelope.message_id),
                tenant_id=envelope.tenant_id,
                actor_id=envelope.actor_id,
                payload={"document_id": str(document.id), "status": document.status},
            )
            session.add(
                OutboxMessage(
                    exchange="app.events",
                    routing_key=KNOWLEDGE_UPDATED,
                    payload=event.model_dump(mode="json"),
                )
            )
        if tenant_cache_prefix:
            await get_cache().delete_prefix(tenant_cache_prefix)
