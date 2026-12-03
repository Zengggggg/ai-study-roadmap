import hashlib
import logging
import time
from dataclasses import dataclass

from fastapi import Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RateLimitResult:
    is_allowed: bool
    limit: int
    remaining: int
    retry_after: int


def request_identity(request: Request) -> str:
    session_token = request.cookies.get("fpt_assist_session")
    if session_token:
        digest = hashlib.sha256(session_token.encode()).hexdigest()[:32]
        return f"session:{digest}"

    forwarded_for = request.headers.get("x-forwarded-for", "").split(",", maxsplit=1)[0].strip()
    client_ip = forwarded_for or (request.client.host if request.client else "unknown")
    digest = hashlib.sha256(client_ip.encode()).hexdigest()[:32]
    return f"ip:{digest}"


async def consume_rate_limit(
    redis: Redis,
    identity: str,
    limit: int,
    window_seconds: int,
    *,
    now: float | None = None,
) -> RateLimitResult | None:
    if limit <= 0 or window_seconds <= 0:
        return None

    current_time = time.time() if now is None else now
    window = int(current_time // window_seconds)
    retry_after = max(1, int(((window + 1) * window_seconds) - current_time))
    key = f"gateway:rate-limit:{identity}:{window}"

    try:
        async with redis.pipeline(transaction=True) as pipeline:
            pipeline.incr(key)
            pipeline.expire(key, window_seconds + 1)
            count, _ = await pipeline.execute()
    except RedisError:
        logger.warning("Redis rate limiter unavailable; allowing request", exc_info=True)
        return None

    request_count = int(count)
    return RateLimitResult(
        is_allowed=request_count <= limit,
        limit=limit,
        remaining=max(0, limit - request_count),
        retry_after=retry_after,
    )
