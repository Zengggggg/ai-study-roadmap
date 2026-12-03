import httpx

from app.core.config import get_settings


async def web_search(query: str, max_results: int = 5) -> list[dict]:
    settings = get_settings()
    if not settings.tavily_api_key:
        return []
    async with httpx.AsyncClient(timeout=10) as client:
        response = await client.post(
            "https://api.tavily.com/search",
            json={
                "api_key": settings.tavily_api_key.get_secret_value(),
                "query": query,
                "max_results": max_results,
                "search_depth": "basic",
            },
        )
    response.raise_for_status()
    return list(response.json().get("results", []))
