from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")
    app_env: str = "development"
    internal_service_token: str
    identity_service_url: str = "http://identity_service:8000"
    orchestrator_service_url: str = "http://conversation_service:8000"
    ticket_service_url: str = "http://ticket_service:8000"
    booking_service_url: str = "http://booking_service:8000"
    knowledge_service_url: str = "http://knowledge_service:8000"
    redis_url: str = "redis://redis:6379/0"
    gateway_rate_limit_requests: int = 120
    gateway_rate_limit_window_seconds: int = 60


@lru_cache
def get_settings():
    return Settings()
