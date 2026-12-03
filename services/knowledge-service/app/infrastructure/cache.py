import json
import logging
from functools import lru_cache
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class RedisJsonCache:
    def __init__(self, redis: Redis, namespace: str = "knowledge") -> None:
        self.redis = redis
        self.namespace = namespace

    def key(self, value: str) -> str:
        return f"{self.namespace}:{value}"

    async def get_json(self, key: str) -> Any | None:
        try:
            value = await self.redis.get(self.key(key))
            return json.loads(value) if value is not None else None
        except (RedisError, json.JSONDecodeError):
            logger.warning("Redis cache read failed", exc_info=True)
            return None

    async def set_json(self, key: str, value: Any, ttl_seconds: int) -> None:
        try:
            await self.redis.set(
                self.key(key),
                json.dumps(value, ensure_ascii=False, separators=(",", ":")),
                ex=ttl_seconds,
            )
        except (RedisError, TypeError, ValueError):
            logger.warning("Redis cache write failed", exc_info=True)

    async def delete_prefix(self, prefix: str) -> None:
        try:
            keys = [key async for key in self.redis.scan_iter(match=self.key(f"{prefix}*"))]
            if keys:
                await self.redis.delete(*keys)
        except RedisError:
            logger.warning("Redis cache invalidation failed", exc_info=True)

    async def close(self) -> None:
        await self.redis.aclose()


@lru_cache
def get_cache() -> RedisJsonCache:
    settings = get_settings()
    redis = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=0.25,
        socket_timeout=0.25,
    )
    return RedisJsonCache(redis)
