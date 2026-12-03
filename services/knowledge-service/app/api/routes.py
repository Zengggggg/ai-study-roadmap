import asyncio
import hashlib
from uuid import UUID, uuid4

from assistant_platform import RequestContext
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_context, get_search_cache, get_session
from app.api.schemas import SearchRequest
from app.application.commands.documents import queue_document
from app.application.queries.search import search
from app.domain.policies import ALLOWED_CONTENT_TYPES
from app.infrastructure.cache import RedisJsonCache
from app.infrastructure.object_storage import put
from app.infrastructure.repositories.documents import DocumentRepository

router = APIRouter(tags=["knowledge"])


@router.post("/api/v1/knowledge/documents", status_code=status.HTTP_202_ACCEPTED)
async def upload(
    file: UploadFile = File(...),
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    if file.content_type not in ALLOWED_CONTENT_TYPES:
        raise HTTPException(415, "unsupported document type")
    raw = await file.read()
    version = hashlib.sha256(raw).hexdigest()
    object_key = f"{context.tenant_id}/{uuid4()}/{file.filename or 'document'}"
    await asyncio.to_thread(put, object_key, raw, file.content_type)
    document = await queue_document(
        session,
        context.tenant_id,
        context.actor_id,
        file.filename or "document",
        file.content_type,
        raw.decode(errors="ignore") if file.content_type != "application/pdf" else "",
        object_key,
        version,
    )
    return {"document_id": document.id, "ingestion_job_id": document.id, "status": document.status}


@router.get("/api/v1/knowledge/jobs/{job_id}")
async def job(
    job_id: UUID,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
):
    document = await DocumentRepository(session).get(context.tenant_id, job_id)
    if not document:
        raise HTTPException(404, "job not found")
    return {"id": document.id, "status": document.status, "error": document.error}


@router.post("/internal/v1/knowledge/search")
async def internal_search(
    body: SearchRequest,
    context: RequestContext = Depends(get_context),
    session: AsyncSession = Depends(get_session),
    cache: RedisJsonCache = Depends(get_search_cache),
):
    chunks = await search(session, context.tenant_id, body.query, cache)
    return {
        "chunks": chunks,
        "has_indexed_documents": bool(chunks)
        or await DocumentRepository(session).has_indexed_documents(context.tenant_id),
    }
