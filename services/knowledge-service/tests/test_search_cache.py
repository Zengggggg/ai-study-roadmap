import asyncio
from uuid import uuid4

from redis.exceptions import ConnectionError

from app.application.queries import search as search_module
from app.infrastructure.cache import RedisJsonCache


class MemoryCache:
    def __init__(self) -> None:
        self.values: dict[str, object] = {}

    async def get_json(self, key: str):
        return self.values.get(key)

    async def set_json(self, key: str, value: object, ttl_seconds: int) -> None:
        assert ttl_seconds > 0
        self.values[key] = value


class UnavailableRedis:
    async def get(self, key: str):
        raise ConnectionError(f"redis unavailable for {key}")

    async def set(self, *args, **kwargs):
        raise ConnectionError("redis unavailable")


def test_search_uses_tenant_scoped_redis_cache(monkeypatch) -> None:
    calls = 0
    hits = [{"text": "cached policy", "source": "policy.txt", "score": 0.9}]

    def fake_qdrant_search(query: str, tenant_id: str, top_k: int):
        nonlocal calls
        calls += 1
        assert query == "Leave policy"
        assert tenant_id
        assert top_k > 0
        return hits

    monkeypatch.setattr(search_module, "qdrant_search", fake_qdrant_search)
    cache = MemoryCache()
    tenant_id = uuid4()

    async def scenario():
        first = await search_module.search(None, tenant_id, "Leave policy", cache)
        second = await search_module.search(None, tenant_id, "  leave   POLICY ", cache)
        return first, second

    first, second = asyncio.run(scenario())

    assert first == hits
    assert second == hits
    assert calls == 1


def test_redis_cache_fails_open_when_redis_is_unavailable() -> None:
    async def scenario():
        cache = RedisJsonCache(UnavailableRedis())
        assert await cache.get_json("search:test") is None
        await cache.set_json("search:test", {"value": 1}, 60)

    asyncio.run(scenario())
