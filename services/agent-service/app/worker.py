import asyncio

from assistant_platform import consume_queue

from app.consumers.agent_events import handle
from app.core.config import get_settings
from app.graph.checkpoints import checkpointed_workflow


async def run():
    settings = get_settings()
    async with checkpointed_workflow() as workflow:

        async def handle_with_workflow(message):
            await handle(message, workflow)

        await asyncio.gather(
            *(
                consume_queue(
                    settings.rabbitmq_url,
                    queue,
                    handle_with_workflow,
                    settings.rabbitmq_prefetch,
                )
                for queue in ("agent.run.q", "agent.resume.q", "agent.tool-results.q")
            )
        )


if __name__ == "__main__":
    asyncio.run(run())
