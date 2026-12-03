from functools import lru_cache

from assistant_platform import ServiceSettings
from pydantic import SecretStr


class Settings(ServiceSettings):
    service_name: str = "agent-service"
    knowledge_service_url: str = "http://knowledge_service:8000"
    ticket_service_url: str = "http://ticket_service:8000"
    booking_service_url: str = "http://booking_service:8000"
    knowledge_request_timeout_seconds: float = 60.0
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    tavily_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
