import asyncio

from fastapi import Request
from redis.exceptions import ConnectionError

from app.rate_limit import consume_rate_limit, request_identity


class FakePipeline:
    def __init__(self, counts: dict[str, int]) -> None:
        self.counts = counts
        self.key = ""

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def incr(self, key: str):
        self.key = key
        return self

    def expire(self, *_):
        return self

    async def execute(self):
        self.counts[self.key] = self.counts.get(self.key, 0) + 1
        return self.counts[self.key], True


class FakeRedis:
    def __init__(self) -> None:
        self.counts: dict[str, int] = {}

    def pipeline(self, *, transaction: bool):
        assert transaction is True
        return FakePipeline(self.counts)


class UnavailableRedis:
    def pipeline(self, *, transaction: bool):
        raise ConnectionError("redis unavailable")


def test_request_identity_hashes_session_token() -> None:
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/api/v1/auth/me",
            "headers": [(b"cookie", b"fpt_assist_session=secret-token")],
            "client": ("127.0.0.1", 1234),
        }
    )

    identity = request_identity(request)

    assert identity.startswith("session:")
    assert "secret-token" not in identity


def test_rate_limit_rejects_requests_over_limit() -> None:
    async def scenario():
        redis = FakeRedis()
        first = await consume_rate_limit(redis, "ip:test", 2, 60, now=120)
        second = await consume_rate_limit(redis, "ip:test", 2, 60, now=120)
        third = await consume_rate_limit(redis, "ip:test", 2, 60, now=120)
        return first, second, third

    first, second, third = asyncio.run(scenario())

    assert first and first.is_allowed
    assert second and second.is_allowed
    assert third and not third.is_allowed
    assert third.remaining == 0


def test_rate_limit_fails_open_when_redis_is_unavailable() -> None:
    result = asyncio.run(
        consume_rate_limit(UnavailableRedis(), "ip:test", 2, 60, now=120)
    )

    assert result is None
