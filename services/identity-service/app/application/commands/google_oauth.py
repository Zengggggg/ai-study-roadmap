import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode
from uuid import UUID

import httpx
from cryptography.fernet import Fernet, InvalidToken
from pwdlib import PasswordHash
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.infrastructure.db.models import CalendarCredentialModel, OAuthStateModel, UserModel

AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"
REVOKE_ENDPOINT = "https://oauth2.googleapis.com/revoke"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events"


class GoogleOAuthError(RuntimeError):
    pass


def configured(settings: Settings) -> bool:
    return bool(
        settings.google_oauth_client_id
        and settings.google_oauth_client_secret
        and settings.google_oauth_redirect_uri
        and settings.google_token_encryption_key
    )


def _secret(value) -> str:
    return value.get_secret_value() if value else ""


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _cipher(settings: Settings) -> Fernet:
    try:
        return Fernet(_secret(settings.google_token_encryption_key).encode())
    except (TypeError, ValueError) as exc:
        raise GoogleOAuthError("GOOGLE_TOKEN_ENCRYPTION_KEY is not a valid Fernet key") from exc


async def authorization_url(
    session: AsyncSession, settings: Settings, purpose: str, user_id: UUID | None
) -> str:
    if not configured(settings):
        raise GoogleOAuthError("Google OAuth is not configured")
    if purpose not in {"login", "calendar"} or (purpose == "calendar" and not user_id):
        raise GoogleOAuthError("invalid OAuth purpose")
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    session.add(
        OAuthStateModel(
            state_hash=_hash(state),
            purpose=purpose,
            user_id=user_id,
            code_verifier=verifier,
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    await session.execute(
        delete(OAuthStateModel).where(OAuthStateModel.expires_at < datetime.now(UTC))
    )
    scopes = ["openid", "email", "profile"]
    if purpose == "calendar":
        scopes.append(CALENDAR_SCOPE)
    params = {
        "client_id": settings.google_oauth_client_id,
        "redirect_uri": settings.google_oauth_redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "include_granted_scopes": "true",
    }
    if purpose == "calendar":
        params.update({"access_type": "offline", "prompt": "consent"})
    return f"{AUTHORIZATION_ENDPOINT}?{urlencode(params)}"


async def callback(
    session: AsyncSession, settings: Settings, code: str, raw_state: str
) -> tuple[str, UserModel | None, dict]:
    state = await session.get(OAuthStateModel, _hash(raw_state))
    if not state or state.expires_at <= datetime.now(UTC):
        raise GoogleOAuthError("OAuth state is invalid or expired")
    purpose, user_id, verifier = state.purpose, state.user_id, state.code_verifier
    await session.delete(state)
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        response = await client.post(
            TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": settings.google_oauth_client_id,
                "client_secret": _secret(settings.google_oauth_client_secret),
                "redirect_uri": settings.google_oauth_redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": verifier,
            },
        )
        if response.is_error:
            raise GoogleOAuthError("Google token exchange failed")
        tokens = response.json()
        if purpose == "calendar":
            assert user_id is not None
            await save_calendar_tokens(session, settings, user_id, tokens)
            return purpose, None, tokens
        profile_response = await client.get(
            USERINFO_ENDPOINT, headers={"Authorization": f"Bearer {tokens['access_token']}"}
        )
        if profile_response.is_error:
            raise GoogleOAuthError("Google profile lookup failed")
        profile = profile_response.json()
    email = str(profile.get("email", "")).strip().lower()
    google_sub = str(profile.get("sub", ""))
    if not email or not google_sub or profile.get("email_verified") is not True:
        raise GoogleOAuthError("Google account email is not verified")
    user = await session.scalar(
        select(UserModel).where(
            (UserModel.google_sub == google_sub) | (func.lower(UserModel.email) == email)
        )
    )
    if not user:
        user = UserModel(
            email=email,
            display_name=str(profile.get("name") or email.split("@")[0]),
            password_hash=PasswordHash.recommended().hash(secrets.token_urlsafe(48)),
            google_sub=google_sub,
            picture_url=profile.get("picture"),
            email_verified=True,
            roles=settings.roles_for_email(email),
        )
        session.add(user)
        await session.flush()
    elif not user.is_active:
        raise GoogleOAuthError("account is disabled")
    else:
        user.google_sub = google_sub
        user.picture_url = profile.get("picture")
        user.email_verified = True
    return purpose, user, tokens


async def save_calendar_tokens(
    session: AsyncSession, settings: Settings, user_id: UUID, tokens: dict
) -> None:
    scopes = set(str(tokens.get("scope", "")).split())
    if CALENDAR_SCOPE not in scopes:
        raise GoogleOAuthError("Calendar permission was not granted")
    cipher = _cipher(settings)
    credential = await session.get(CalendarCredentialModel, user_id)
    if not credential:
        credential = CalendarCredentialModel(
            user_id=user_id,
            access_token_encrypted="",
            scopes="",
            expires_at=datetime.now(UTC),
        )
        session.add(credential)
    credential.access_token_encrypted = cipher.encrypt(
        str(tokens["access_token"]).encode()
    ).decode()
    if tokens.get("refresh_token"):
        credential.refresh_token_encrypted = cipher.encrypt(
            str(tokens["refresh_token"]).encode()
        ).decode()
    credential.scopes = " ".join(sorted(scopes))
    credential.expires_at = datetime.now(UTC) + timedelta(
        seconds=max(60, int(tokens.get("expires_in", 3600)))
    )


async def calendar_token(session: AsyncSession, settings: Settings, user_id: UUID) -> str | None:
    credential = await session.get(CalendarCredentialModel, user_id)
    if not credential:
        return None
    cipher = _cipher(settings)
    try:
        if credential.expires_at > datetime.now(UTC) + timedelta(minutes=1):
            return cipher.decrypt(credential.access_token_encrypted.encode()).decode()
        if not credential.refresh_token_encrypted:
            return None
        refresh_token = cipher.decrypt(credential.refresh_token_encrypted.encode()).decode()
    except InvalidToken as exc:
        raise GoogleOAuthError("stored Google credential cannot be decrypted") from exc
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        response = await client.post(
            TOKEN_ENDPOINT,
            data={
                "client_id": settings.google_oauth_client_id,
                "client_secret": _secret(settings.google_oauth_client_secret),
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
        )
    if response.is_error:
        raise GoogleOAuthError("Google token refresh failed")
    tokens = response.json()
    await save_calendar_tokens(session, settings, user_id, {**tokens, "scope": credential.scopes})
    return str(tokens["access_token"])


async def disconnect_calendar(session: AsyncSession, settings: Settings, user_id: UUID) -> None:
    credential = await session.get(CalendarCredentialModel, user_id)
    if not credential:
        return
    token = (
        _cipher(settings)
        .decrypt((credential.refresh_token_encrypted or credential.access_token_encrypted).encode())
        .decode()
    )
    await session.delete(credential)
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        try:
            await client.post(REVOKE_ENDPOINT, params={"token": token})
        except httpx.HTTPError:
            pass
