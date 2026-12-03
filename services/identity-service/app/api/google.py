from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import current_claims, get_session
from app.api.schemas import UserResponse
from app.api.tokens import decode_token, issue_token
from app.application.commands.google_oauth import (
    GoogleOAuthError,
    authorization_url,
    calendar_token,
    callback,
    configured,
    disconnect_calendar,
)
from app.core.config import get_settings
from app.infrastructure.db.models import CalendarCredentialModel, UserModel

router = APIRouter(prefix="/api/v1/auth/google", tags=["google-oauth"])
internal_router = APIRouter(prefix="/internal/v1/calendar", tags=["calendar-internal"])


class CallbackRequest(BaseModel):
    code: str
    state: str


def optional_claims(authorization: str | None) -> dict | None:
    if not authorization or not authorization.startswith("Bearer "):
        return None
    return decode_token(
        authorization.removeprefix("Bearer "), get_settings().internal_service_token
    )


@router.get("/configuration")
async def configuration() -> dict:
    return {"configured": configured(get_settings())}


@router.get("/authorize")
async def authorize(
    purpose: str,
    authorization: str | None = Header(default=None),
    session: AsyncSession = Depends(get_session),
) -> dict:
    claims = optional_claims(authorization)
    user_id = UUID(claims["sub"]) if claims else None
    if user_id:
        user = await session.get(UserModel, user_id)
        if not user or not user.is_active:
            raise HTTPException(401, "account is disabled")
    try:
        return {
            "authorization_url": await authorization_url(session, get_settings(), purpose, user_id)
        }
    except GoogleOAuthError as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/callback")
async def oauth_callback(
    body: CallbackRequest, session: AsyncSession = Depends(get_session)
) -> dict:
    settings = get_settings()
    try:
        purpose, user, _ = await callback(session, settings, body.code, body.state)
    except GoogleOAuthError as exc:
        raise HTTPException(400, str(exc)) from exc
    if purpose == "calendar":
        return {"purpose": purpose}
    assert user is not None
    token = issue_token(
        user.id,
        user.tenant_id,
        user.roles,
        user.email,
        user.display_name,
        settings.internal_service_token,
        settings.access_token_ttl_seconds,
    )
    return {
        "purpose": purpose,
        "access_token": token,
        "user": UserResponse(
            id=user.id,
            tenant_id=user.tenant_id,
            email=user.email,
            display_name=user.display_name,
            roles=user.roles,
        ),
    }


@router.get("/calendar/status")
async def calendar_status(
    claims: dict = Depends(current_claims), session: AsyncSession = Depends(get_session)
) -> dict:
    credential = await session.get(CalendarCredentialModel, UUID(claims["sub"]))
    return {
        "connected": credential is not None,
        "expires_at": credential.expires_at.isoformat() if credential else None,
    }


@router.delete("/calendar", status_code=204)
async def disconnect(
    claims: dict = Depends(current_claims), session: AsyncSession = Depends(get_session)
) -> None:
    await disconnect_calendar(session, get_settings(), UUID(claims["sub"]))


@internal_router.get("/token/{user_id}")
async def internal_token(
    user_id: UUID,
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> dict:
    if request.headers.get("x-internal-token") != get_settings().internal_service_token:
        raise HTTPException(401, "invalid service credentials")
    try:
        token = await calendar_token(session, get_settings(), user_id)
    except GoogleOAuthError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"access_token": token}
