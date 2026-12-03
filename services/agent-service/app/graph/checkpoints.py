import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.errors import UndefinedTable

from app.core.config import get_settings
from app.graph.workflow import build_workflow

# Serializes LangGraph checkpoint migrations across worker replicas. The saver uses a
# session-level PostgreSQL lock, so setup stays safe even when several processes start
# at the same time.
CHECKPOINT_SETUP_LOCK_ID = 7_493_182_640


def thread_config(run_id: str) -> dict:
    return {"configurable": {"thread_id": run_id}}


@asynccontextmanager
async def checkpoint_saver(database_url: str) -> AsyncIterator[AsyncPostgresSaver]:
    dsn = database_url.replace("postgresql+psycopg://", "postgresql://")
    async with AsyncPostgresSaver.from_conn_string(dsn) as saver:
        yield saver


async def setup_checkpoints(saver: AsyncPostgresSaver) -> None:
    await saver.conn.execute("SELECT pg_advisory_lock(%s)", (CHECKPOINT_SETUP_LOCK_ID,))
    try:
        await saver.setup()
    finally:
        await saver.conn.execute("SELECT pg_advisory_unlock(%s)", (CHECKPOINT_SETUP_LOCK_ID,))


async def migrate_checkpoints(database_url: str) -> None:
    async with checkpoint_saver(database_url) as saver:
        await setup_checkpoints(saver)


async def require_checkpoint_schema(saver: AsyncPostgresSaver) -> None:
    message = "Run python -m app.graph.checkpoints before starting the Agent worker"
    try:
        cursor = await saver.conn.execute("SELECT max(v) AS version FROM checkpoint_migrations")
        row = await cursor.fetchone()
    except UndefinedTable as exc:
        raise RuntimeError(message) from exc
    if not row or row["version"] is None or row["version"] < len(saver.MIGRATIONS) - 1:
        raise RuntimeError(message)


@asynccontextmanager
async def checkpointed_workflow():
    settings = get_settings()
    async with checkpoint_saver(settings.database_url) as saver:
        if settings.app_env in {"development", "test"}:
            await setup_checkpoints(saver)
        else:
            await require_checkpoint_schema(saver)
        yield build_workflow(saver)


if __name__ == "__main__":
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise SystemExit("Set DATABASE_URL to the Agent PostgreSQL database before migrating")

    # Psycopg needs a selector event loop on Windows.
    with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
        runner.run(migrate_checkpoints(database_url))
