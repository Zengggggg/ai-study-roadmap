from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from fastapi import HTTPException, status


def issue_token(
    user_id: UUID,
    tenant_id: UUID,
    roles: list[str],
    email: str,
    display_name: str,
    secret: str,
    ttl: int,
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "tenant_id": str(tenant_id),
            "roles": roles,
            "email": email,
            "display_name": display_name,
            "iat": now,
            "exp": now + timedelta(seconds=ttl),
        },
        secret,
        algorithm="HS256",
    )


def decode_token(token: str, secret: str) -> dict:
    try:
        return jwt.decode(token, secret, algorithms=["HS256"])
    except jwt.PyJWTError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid access token") from exc
