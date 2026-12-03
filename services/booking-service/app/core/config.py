from functools import lru_cache

from assistant_platform import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "booking-service"
    identity_service_url: str = "http://identity_service:8000"
    request_timeout_seconds: float = 10.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
