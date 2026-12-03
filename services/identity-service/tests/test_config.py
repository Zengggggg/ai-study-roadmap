from app.core.config import Settings
from assistant_platform.db import async_database_url
from sqlalchemy.dialects.postgresql.asyncpg import PGDialect_asyncpg


def settings(**overrides) -> Settings:
    return Settings(
        database_url="sqlite+aiosqlite://",
        internal_service_token="test-token",
        _env_file=None,
        **overrides,
    )


def test_admin_email_matching_is_normalized() -> None:
    value = settings(admin_emails="admin@example.com, other@example.com")
    assert value.roles_for_email(" ADMIN@example.com ") == ["admin"]
    assert value.roles_for_email("user@example.com") == ["user"]


def test_libpq_tls_mode_is_preserved_when_using_asyncpg() -> None:
    url = async_database_url("postgresql+psycopg://db.example.test/staging?sslmode=require")

    _, connection_options = PGDialect_asyncpg().create_connect_args(url)
    assert url.drivername == "postgresql+asyncpg"
    assert connection_options["ssl"] == "require"
    assert "sslmode" not in connection_options
