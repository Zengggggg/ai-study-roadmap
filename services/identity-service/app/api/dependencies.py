from collections.abc import AsyncIterator
from uuid import UUID

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.tokens import decode_token
from app.core.config import get_settings
from app.infrastructure.db.models import UserModel
from app.infrastructure.db.session import database


async def get_session() -> AsyncIterator[AsyncSession]:
    async with database.session() as session:
        yield session


async def current_claims(
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "missing access token")
    claims = decode_token(
        authorization.removeprefix("Bearer "), get_settings().internal_service_token
    )
    user = await session.get(UserModel, UUID(claims["sub"]))
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "account is disabled")
    return claims
