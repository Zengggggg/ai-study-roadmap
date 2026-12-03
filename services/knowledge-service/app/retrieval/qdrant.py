from functools import lru_cache
from uuid import NAMESPACE_URL, uuid5

from qdrant_client import QdrantClient, models

from app.core.config import get_settings
from app.ingestion.chunks import Chunk


@lru_cache(maxsize=1)
def client() -> QdrantClient:
    settings = get_settings()
    return QdrantClient(
        url=settings.qdrant_url,
        api_key=settings.qdrant_api_key or None,
        check_compatibility=False,
    )


def upsert(chunks: list[Chunk], tenant_id: str) -> None:
    if not chunks:
        return
    settings = get_settings()
    store = client()
    if not store.collection_exists(settings.qdrant_collection):
        store.create_collection(
            settings.qdrant_collection,
            vectors_config=models.VectorParams(
                size=store.get_embedding_size(settings.qdrant_embedding_model),
                distance=models.Distance.COSINE,
            ),
        )
    store.upload_collection(
        collection_name=settings.qdrant_collection,
        vectors=[
            models.Document(text=chunk.text, model=settings.qdrant_embedding_model)
            for chunk in chunks
        ],
        payload=[
            {
                "tenant_id": tenant_id,
                "document": chunk.text,
                "source": chunk.source,
                "page": chunk.page,
                "document_version": chunk.version,
                "extraction": chunk.extraction,
            }
            for chunk in chunks
        ],
        ids=[str(uuid5(NAMESPACE_URL, f"assistant-policy:{chunk.id}")) for chunk in chunks],
        wait=True,
        max_retries=3,
    )


def search(query: str, tenant_id: str, top_k: int) -> list[dict]:
    settings = get_settings()
    store = client()
    if not store.collection_exists(settings.qdrant_collection):
        return []
    response = store.query_points(
        collection_name=settings.qdrant_collection,
        query=models.Document(text=query, model=settings.qdrant_embedding_model),
        query_filter=models.Filter(
            must=[models.FieldCondition(key="tenant_id", match=models.MatchValue(value=tenant_id))]
        ),
        limit=top_k,
        score_threshold=settings.qdrant_score_threshold,
        with_payload=True,
    )
    return [
        {
            "text": str((point.payload or {}).get("document", "")),
            "source": str((point.payload or {}).get("source", "")),
            "page": int((point.payload or {}).get("page", 0)),
            "document_version": str((point.payload or {}).get("document_version", "")),
            "score": float(point.score),
        }
        for point in response.points
    ]
