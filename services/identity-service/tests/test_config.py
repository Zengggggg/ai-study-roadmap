from app.core.config import Settings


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
