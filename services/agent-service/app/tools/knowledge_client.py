import httpx

from app.core.config import get_settings


async def search(query: str, headers: dict[str, str]) -> dict:
    settings = get_settings()
    timeout = httpx.Timeout(settings.knowledge_request_timeout_seconds, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.post(
            f"{settings.knowledge_service_url}/internal/v1/knowledge/search",
            json={"query": query},
            headers=headers,
        )
        response.raise_for_status()
        return response.json()
