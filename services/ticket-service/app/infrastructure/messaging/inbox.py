from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import InboxMessage


async def claim(session: AsyncSession, message_id: UUID) -> bool:
    if await session.get(InboxMessage, message_id):
        return False
    session.add(InboxMessage(message_id=message_id))
    await session.flush()
    return True
