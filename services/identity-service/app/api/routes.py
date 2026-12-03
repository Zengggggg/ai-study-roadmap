from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import current_claims, get_session
from app.api.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.api.tokens import issue_token
from app.application.commands.auth import authenticate, register
from app.core.config import get_settings
from app.core.exceptions import InvalidCredentialsError

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


def response(user) -> TokenResponse:
    settings = get_settings()
    return TokenResponse(
        access_token=issue_token(
            user.id,
            user.tenant_id,
            user.roles,
            user.email,
            user.display_name,
            settings.internal_service_token,
            settings.access_token_ttl_seconds,
        ),
        user=UserResponse(
            id=user.id,
            tenant_id=user.tenant_id,
            email=user.email,
            display_name=user.display_name,
            roles=user.roles,
        ),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register_route(body: RegisterRequest, session: AsyncSession = Depends(get_session)):
    try:
        return response(await register(session, body.email, body.password, body.display_name))
    except ValueError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    try:
        return response(await authenticate(session, body.email, body.password))
    except InvalidCredentialsError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid credentials") from exc


@router.get("/me")
async def me(claims: dict = Depends(current_claims)):
    return claims


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout():
    return None


@router.post("/introspect")
async def introspect(claims: dict = Depends(current_claims)):
    return claims
