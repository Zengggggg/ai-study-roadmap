from functools import lru_cache

from assistant_platform import ServiceSettings


class Settings(ServiceSettings):
    service_name: str = "conversation-service"


@lru_cache
def get_settings() -> Settings:
    return Settings()
