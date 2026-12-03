from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.routes import router
from app.core.config import get_settings
from app.infrastructure.db.models import Base
from app.infrastructure.db.session import database


@asynccontextmanager
async def lifespan(_: FastAPI):
    await database.create_development_schema(Base.metadata, get_settings().app_env)
    yield
    await database.engine.dispose()


app = FastAPI(title="Conversation Service", lifespan=lifespan)
app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok", "service": "conversation-service"}
