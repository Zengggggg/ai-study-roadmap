import asyncio
import hashlib
import logging
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.infrastructure.cache import RedisJsonCache
from app.infrastructure.repositories.documents import DocumentRepository
from app.retrieval.qdrant import search as qdrant_search

logger = logging.getLogger(__name__)


def search_cache_key(tenant_id: UUID, query: str, top_k: int) -> str:
    normalized_query = " ".join(query.casefold().split())
    query_digest = hashlib.sha256(normalized_query.encode()).hexdigest()
    return f"search:{tenant_id}:{top_k}:{query_digest}"


async def search(
    session: AsyncSession,
    tenant_id: UUID,
    query: str,
    cache: RedisJsonCache | None = None,
):
    settings = get_settings()
    cache_key = search_cache_key(tenant_id, query, settings.rag_top_k)
    if cache:
        cached = await cache.get_json(cache_key)
        if cached is not None:
            return cached

    try:
        hits = await asyncio.to_thread(qdrant_search, query, str(tenant_id), settings.rag_top_k)
        if hits:
            if cache:
                await cache.set_json(cache_key, hits, settings.knowledge_cache_ttl_seconds)
            return hits
    except Exception:
        logger.exception("Qdrant search failed; using the PostgreSQL fallback")
    rows = await DocumentRepository(session).search(tenant_id, query)
    results = [
        {
            "document_id": str(row.id),
            "text": row.content[:1000],
            "source": row.filename,
            "version": 1,
        }
        for row in rows
    ]
    if cache:
        await cache.set_json(cache_key, results, settings.knowledge_cache_ttl_seconds)
    return results
