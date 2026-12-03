import asyncio
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.commands import google_oauth
from app.core.config import Settings, get_settings
from app.infrastructure.db.models import OAuthStateModel, UserModel


@pytest.fixture
def identity_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "test-only-key-for-signing-identity-tokens")
    monkeypatch.setenv("ADMIN_EMAILS", "admin@example.com")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


def test_password_registration_cannot_grant_admin(identity_settings: Settings) -> None:
    from app.api.admin import router as admin_router
    from app.api.dependencies import get_session
    from app.api.routes import router as auth_router

    assert identity_settings.roles_for_email("admin@example.com") == ["admin"]
    users: dict[UUID, UserModel] = {}

    def add_user(user: UserModel) -> None:
        user.id = uuid4()
        user.tenant_id = uuid4()
        user.is_active = True
        users[user.id] = user

    session = Mock(spec=AsyncSession)
    session.scalar.return_value = None
    session.add.side_effect = add_user
    session.get.side_effect = lambda _model, user_id: users.get(user_id)

    app = FastAPI()
    app.include_router(auth_router)
    app.include_router(admin_router)
    app.dependency_overrides[get_session] = lambda: session

    async def register_and_check_access() -> None:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            registration = await client.post(
                "/api/v1/auth/register",
                json={
                    "email": "admin@example.com",
                    "password": "test-password",
                    "display_name": "New User",
                },
            )
            assert registration.status_code == 201
            result = registration.json()
            assert result["user"]["roles"] == ["user"]

            admin = await client.get(
                "/api/v1/admin/users",
                headers={"Authorization": f"Bearer {result['access_token']}"},
            )
            assert admin.status_code == 403

    asyncio.run(register_and_check_access())


def test_google_login_requires_explicit_email_verification(
    identity_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    session = Mock(spec=AsyncSession)
    session.get.return_value = OAuthStateModel(
        purpose="login",
        code_verifier="test-verifier",
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    session.scalar.return_value = None
    client = Mock(spec=httpx.AsyncClient)
    client.post.return_value = httpx.Response(200, json={"access_token": "test-token"})
    client.get.return_value = httpx.Response(
        200, json={"email": "admin@example.com", "sub": "google-user"}
    )
    client_context = MagicMock()
    client_context.__aenter__.return_value = client
    monkeypatch.setattr(httpx, "AsyncClient", Mock(return_value=client_context))

    with pytest.raises(google_oauth.GoogleOAuthError, match="email is not verified"):
        asyncio.run(google_oauth.callback(session, identity_settings, "code", "state"))

    session.add.assert_not_called()
