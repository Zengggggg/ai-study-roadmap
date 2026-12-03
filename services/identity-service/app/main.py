from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.admin import router as admin_router
from app.api.google import internal_router as calendar_internal_router
from app.api.google import router as google_router
from app.api.routes import router
from app.core.config import get_settings
from app.infrastructure.db.models import Base
from app.infrastructure.db.session import database


@asynccontextmanager
async def lifespan(_: FastAPI):
    await database.create_development_schema(Base.metadata, get_settings().app_env)
    yield
    await database.engine.dispose()


app = FastAPI(title="Identity Service", lifespan=lifespan)
app.include_router(router)
app.include_router(admin_router)
app.include_router(google_router)
app.include_router(calendar_internal_router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "identity-service"}


@app.get("/.well-known/jwks.json")
async def jwks():
    return {"keys": []}
