from functools import lru_cache

from assistant_platform import ServiceSettings
from pydantic import SecretStr


class Settings(ServiceSettings):
    service_name: str = "identity-service"
    access_token_ttl_seconds: int = 3600
    request_timeout_seconds: float = 10.0
    google_oauth_client_id: str = ""
    google_oauth_client_secret: SecretStr | None = None
    google_oauth_redirect_uri: str = ""
    google_token_encryption_key: SecretStr | None = None
    admin_emails: str = ""

    def roles_for_email(self, email: str) -> list[str]:
        configured = {item.strip().lower() for item in self.admin_emails.split(",") if item.strip()}
        return ["admin"] if email.strip().lower() in configured else ["user"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
