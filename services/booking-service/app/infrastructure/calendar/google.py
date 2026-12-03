from datetime import datetime
from uuid import UUID

import httpx

from app.core.config import get_settings

GOOGLE_CALENDAR_API = "https://www.googleapis.com/calendar/v3"


async def access_token(user_id: UUID) -> str | None:
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        response = await client.get(
            f"{settings.identity_service_url}/internal/v1/calendar/token/{user_id}",
            headers={"x-internal-token": settings.internal_service_token},
        )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json().get("access_token")


async def availability(user_id: UUID, starts_at: datetime, ends_at: datetime) -> bool | None:
    token = await access_token(user_id)
    if not token:
        return None
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        response = await client.post(
            f"{GOOGLE_CALENDAR_API}/freeBusy",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "timeMin": starts_at.isoformat(),
                "timeMax": ends_at.isoformat(),
                "items": [{"id": "primary"}],
            },
        )
    response.raise_for_status()
    return not response.json().get("calendars", {}).get("primary", {}).get("busy", [])


async def create_event(
    user_id: UUID,
    *,
    title: str,
    description: str,
    starts_at: datetime,
    ends_at: datetime,
) -> dict | None:
    token = await access_token(user_id)
    if not token:
        return None
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        response = await client.post(
            f"{GOOGLE_CALENDAR_API}/calendars/primary/events",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "summary": title,
                "description": description,
                "start": {"dateTime": starts_at.isoformat()},
                "end": {"dateTime": ends_at.isoformat()},
            },
        )
    response.raise_for_status()
    return response.json()


async def delete_event(user_id: UUID, event_id: str) -> None:
    token = await access_token(user_id)
    if not token:
        return
    settings = get_settings()
    async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
        response = await client.delete(
            f"{GOOGLE_CALENDAR_API}/calendars/primary/events/{event_id}",
            headers={"Authorization": f"Bearer {token}"},
        )
    if response.status_code not in {204, 404}:
        response.raise_for_status()
