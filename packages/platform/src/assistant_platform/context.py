from dataclasses import dataclass
from uuid import UUID

from fastapi import HTTPException, Request, status


@dataclass(frozen=True, slots=True)
class RequestContext:
    tenant_id: UUID
    actor_id: UUID
    roles: frozenset[str]
    request_id: str


def require_internal_context(request: Request, token: str) -> RequestContext:
    if request.headers.get("x-internal-token") != token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid service credentials")
    try:
        return RequestContext(
            tenant_id=UUID(request.headers["x-tenant-id"]),
            actor_id=UUID(request.headers["x-actor-id"]),
            roles=frozenset(
                filter(None, request.headers.get("x-roles", "").split(","))
            ),
            request_id=request.headers.get("x-request-id", "unknown"),
        )
    except (KeyError, ValueError) as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "invalid request context"
        ) from exc
