from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings
from app.infrastructure.cache import get_cache
from app.infrastructure.db.models import Base
from app.infrastructure.db.session import database


@asynccontextmanager
async def lifespan(_: FastAPI):
    await database.create_development_schema(Base.metadata, get_settings().app_env)
    try:
        yield
    finally:
        await get_cache().close()
        get_cache.cache_clear()
        await database.engine.dispose()


app = FastAPI(title="Knowledge Service", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "knowledge-service"}
