from functools import lru_cache

from assistant_platform import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "knowledge-service"
    qdrant_url: str = "http://qdrant:6333"
    object_storage_endpoint: str = "http://object-storage:9000"
    object_storage_access_key: str = ""
    object_storage_secret_key: str = ""
    object_storage_use_task_role: bool = False
    object_storage_bucket: str = "knowledge-documents"
    qdrant_collection: str = "fpt_policies"
    qdrant_api_key: str = ""
    qdrant_embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    qdrant_score_threshold: float = 0.25
    rag_top_k: int = 4
    knowledge_cache_ttl_seconds: int = 300


@lru_cache
def get_settings():
    return Settings()
