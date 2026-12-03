import asyncio
from contextlib import asynccontextmanager
from urllib.parse import quote
from uuid import uuid4

import httpx
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from redis.asyncio import Redis

from app.config import get_settings
from app.rate_limit import consume_rate_limit, request_identity

SESSION_COOKIE = "fpt_assist_session"
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.redis = Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=0.25,
        socket_timeout=0.25,
    )
    try:
        yield
    finally:
        await app.state.redis.aclose()


app = FastAPI(title="Assistant API Gateway", lifespan=lifespan)


@app.middleware("http")
async def apply_rate_limit(request: Request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)

    result = await consume_rate_limit(
        request.app.state.redis,
        request_identity(request),
        settings.gateway_rate_limit_requests,
        settings.gateway_rate_limit_window_seconds,
    )
    if result and not result.is_allowed:
        return JSONResponse(
            status_code=429,
            content={"detail": "Too many requests. Please try again later."},
            headers={
                "Retry-After": str(result.retry_after),
                "X-RateLimit-Limit": str(result.limit),
                "X-RateLimit-Remaining": "0",
            },
        )

    response = await call_next(request)
    if result:
        response.headers["X-RateLimit-Limit"] = str(result.limit)
        response.headers["X-RateLimit-Remaining"] = str(result.remaining)
    return response


async def request_json(method: str, url: str, **kwargs):
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.request(method, url, **kwargs)
    if response.status_code >= 400:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise HTTPException(response.status_code, detail)
    return response


async def claims(request: Request) -> dict:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Vui lòng đăng nhập")
    response = await request_json(
        "POST",
        f"{settings.identity_service_url}/api/v1/auth/introspect",
        headers={"Authorization": f"Bearer {token}"},
    )
    return response.json()


async def google_configuration() -> bool:
    response = await request_json(
        "GET", f"{settings.identity_service_url}/api/v1/auth/google/configuration"
    )
    return bool(response.json().get("configured"))


async def service_headers(request: Request) -> dict[str, str]:
    user = await claims(request)
    return {
        "x-internal-token": settings.internal_service_token,
        "x-tenant-id": user["tenant_id"],
        "x-actor-id": user["sub"],
        "x-roles": ",".join(user.get("roles", [])),
        "x-request-id": request.headers.get(
            "x-correlation-id", request.headers.get("x-request-id", str(uuid4()))
        ),
    }


def auth_payload(
    user: dict | None, *, google_configured: bool = False, calendar_connected: bool = False
):
    profile = None
    if user:
        roles = user.get("roles", ["user"])
        profile = {
            **user,
            "user_id": user.get("id", user.get("sub")),
            "name": user.get("display_name", user.get("name")),
            "role": "admin" if "admin" in roles else "user",
        }
    return {
        "configured": True,
        "google_configured": google_configured,
        "password_configured": True,
        "authenticated": bool(profile),
        "user": profile,
        "calendar": {"connected": calendar_connected},
    }


@app.get("/health")
@app.get("/health/live")
async def health():
    return {"status": "ok", "service": "api-gateway"}


@app.get("/api/v1/auth/me")
async def me(request: Request):
    is_google_configured = await google_configuration()
    if not request.cookies.get(SESSION_COOKIE):
        return auth_payload(None, google_configured=is_google_configured)
    try:
        user = await claims(request)
        token = request.cookies[SESSION_COOKIE]
        calendar = await request_json(
            "GET",
            f"{settings.identity_service_url}/api/v1/auth/google/calendar/status",
            headers={"Authorization": f"Bearer {token}"},
        )
        return auth_payload(
            user,
            google_configured=is_google_configured,
            calendar_connected=bool(calendar.json().get("connected")),
        )
    except HTTPException:
        return auth_payload(None, google_configured=is_google_configured)


async def authenticate(operation: str, request: Request, response: Response):
    body = await request.json()
    if operation == "register" and not body.get("display_name"):
        body["display_name"] = body["email"].split("@")[0]
    upstream = await request_json(
        "POST", f"{settings.identity_service_url}/api/v1/auth/{operation}", json=body
    )
    result = upstream.json()
    response.set_cookie(
        SESSION_COOKIE,
        result["access_token"],
        max_age=3600,
        httponly=True,
        secure=settings.app_env not in {"development", "test"},
        samesite="lax",
    )
    return auth_payload(result["user"], google_configured=await google_configuration())


@app.post("/api/v1/auth/login")
async def login(request: Request, response: Response):
    return await authenticate("login", request, response)


@app.post("/api/v1/auth/register", status_code=201)
async def register(request: Request, response: Response):
    return await authenticate("register", request, response)


@app.post("/api/v1/auth/logout", status_code=204)
async def logout(response: Response):
    response.delete_cookie(SESSION_COOKIE)


@app.get("/api/v1/auth/google/login", include_in_schema=False)
async def google_login() -> RedirectResponse:
    try:
        result = await request_json(
            "GET",
            f"{settings.identity_service_url}/api/v1/auth/google/authorize",
            params={"purpose": "login"},
        )
        return RedirectResponse(result.json()["authorization_url"], status_code=303)
    except HTTPException as exc:
        return RedirectResponse(f"/?auth_error={quote(str(exc.detail))}", status_code=303)


@app.get("/api/v1/auth/google/calendar/connect", include_in_schema=False)
async def google_calendar_connect(request: Request) -> RedirectResponse:
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return RedirectResponse("/?auth_error=" + quote("Vui lòng đăng nhập"), status_code=303)
    try:
        result = await request_json(
            "GET",
            f"{settings.identity_service_url}/api/v1/auth/google/authorize",
            params={"purpose": "calendar"},
            headers={"Authorization": f"Bearer {token}"},
        )
        return RedirectResponse(result.json()["authorization_url"], status_code=303)
    except HTTPException as exc:
        return RedirectResponse(f"/?auth_error={quote(str(exc.detail))}", status_code=303)


@app.get("/api/v1/auth/google/callback", include_in_schema=False)
async def google_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
):
    if error or not code or not state:
        return RedirectResponse(
            f"/?auth_error={quote(error or 'Invalid OAuth callback')}", status_code=303
        )
    try:
        result = (
            await request_json(
                "POST",
                f"{settings.identity_service_url}/api/v1/auth/google/callback",
                json={"code": code, "state": state},
            )
        ).json()
    except HTTPException as exc:
        return RedirectResponse(f"/?auth_error={quote(str(exc.detail))}", status_code=303)
    redirect = RedirectResponse(
        "/?calendar=connected" if result["purpose"] == "calendar" else "/?auth=success",
        status_code=303,
    )
    if result.get("access_token"):
        redirect.set_cookie(
            SESSION_COOKIE,
            result["access_token"],
            max_age=3600,
            httponly=True,
            secure=settings.app_env not in {"development", "test"},
            samesite="lax",
        )
    return redirect


@app.delete("/api/v1/auth/google/calendar", status_code=204)
async def google_calendar_disconnect(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        raise HTTPException(401, "Vui lòng đăng nhập")
    await request_json(
        "DELETE",
        f"{settings.identity_service_url}/api/v1/auth/google/calendar",
        headers={"Authorization": f"Bearer {token}"},
    )


@app.post("/api/v1/conversations", status_code=201)
async def create_conversation(request: Request):
    upstream = await request_json(
        "POST",
        f"{settings.orchestrator_service_url}/api/v1/conversations",
        json=await request.json(),
        headers=await service_headers(request),
    )
    data = upstream.json()
    return {**data, "conversation_id": data["id"]}


@app.post("/api/v1/conversations/{conversation_id}/messages", status_code=202)
async def send_message(conversation_id: str, request: Request):
    body = await request.json()
    return (
        await request_json(
            "POST",
            f"{settings.orchestrator_service_url}/api/v1/conversations/{conversation_id}/messages",
            json={"content": body.get("message", body.get("content"))},
            headers=await service_headers(request),
        )
    ).json()


@app.get("/api/v1/runs/{run_id}")
async def get_run(run_id: str, request: Request):
    return (
        await request_json(
            "GET",
            f"{settings.orchestrator_service_url}/api/v1/runs/{run_id}",
            headers=await service_headers(request),
        )
    ).json()


@app.get("/api/v1/runs/{run_id}/events")
async def run_events(run_id: str, request: Request):
    headers = await service_headers(request)
    if request.headers.get("last-event-id"):
        headers["last-event-id"] = request.headers["last-event-id"]

    async def stream():
        async with httpx.AsyncClient(timeout=None) as client:  # noqa: SIM117
            async with client.stream(
                "GET",
                f"{settings.orchestrator_service_url}/api/v1/runs/{run_id}/events",
                headers=headers,
            ) as upstream:
                if upstream.status_code >= 400:
                    raise HTTPException(upstream.status_code, await upstream.aread())
                async for chunk in upstream.aiter_bytes():
                    yield chunk

    return StreamingResponse(stream(), media_type="text/event-stream")


@app.post("/api/v1/approvals/{approval_id}/decision", status_code=202)
async def decide(approval_id: str, request: Request):
    body = await request.json()
    return (
        await request_json(
            "POST",
            f"{settings.orchestrator_service_url}/api/v1/approvals/{approval_id}/decision",
            json={"decision": body["decision"]},
            headers=await service_headers(request),
        )
    ).json()


async def proxy(request: Request, base: str, path: str):
    body = await request.body()
    headers = await service_headers(request)
    if request.headers.get("content-type"):
        headers["content-type"] = request.headers["content-type"]
    if request.headers.get("idempotency-key"):
        headers["idempotency-key"] = request.headers["idempotency-key"]
    upstream = await request_json(
        request.method, f"{base}/{path}", params=request.query_params, content=body, headers=headers
    )
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        media_type=upstream.headers.get("content-type"),
    )


@app.get("/api/v1/admin/summary")
async def admin_summary(request: Request):
    headers = await service_headers(request)
    urls = (
        f"{settings.identity_service_url}/api/v1/admin/users/summary",
        f"{settings.ticket_service_url}/api/v1/admin/tickets/summary",
        f"{settings.booking_service_url}/api/v1/admin/bookings/summary",
    )
    responses = await asyncio.gather(*(request_json("GET", url, headers=headers) for url in urls))
    summary = {}
    for response in responses:
        summary.update(response.json())
    return {
        "users": summary.get("users_total", 0),
        "active_users": summary.get("users_active", 0),
        "tickets": summary.get("tickets_total", 0),
        "open_tickets": summary.get("tickets_pending", 0),
        "bookings": summary.get("bookings_total", 0),
        "scheduled_bookings": summary.get("bookings_scheduled", 0),
    }


@app.api_route("/api/v1/admin/users{path:path}", methods=["GET", "PATCH", "DELETE"])
async def admin_users(path: str, request: Request):
    return await proxy(request, settings.identity_service_url, f"api/v1/admin/users{path}")


@app.api_route("/api/v1/admin/tickets{path:path}", methods=["GET", "PATCH"])
async def admin_tickets(path: str, request: Request):
    return await proxy(request, settings.ticket_service_url, f"api/v1/admin/tickets{path}")


@app.api_route("/api/v1/admin/bookings{path:path}", methods=["GET", "PATCH"])
async def admin_bookings(path: str, request: Request):
    return await proxy(request, settings.booking_service_url, f"api/v1/admin/bookings{path}")


@app.api_route("/api/v1/tickets{path:path}", methods=["GET", "POST", "PATCH"])
async def tickets(path: str, request: Request):
    return await proxy(request, settings.ticket_service_url, f"api/v1/tickets{path}")


@app.api_route("/api/v1/bookings{path:path}", methods=["GET", "POST", "PATCH"])
async def bookings(path: str, request: Request):
    return await proxy(request, settings.booking_service_url, f"api/v1/bookings{path}")


@app.api_route("/api/v1/knowledge{path:path}", methods=["GET", "POST"])
async def knowledge(path: str, request: Request):
    return await proxy(request, settings.knowledge_service_url, f"api/v1/knowledge{path}")
