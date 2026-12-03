from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import InboxMessage


async def claim(session: AsyncSession, message_id):
    if await session.get(InboxMessage, message_id):
        return False
    session.add(InboxMessage(message_id=message_id))
    return True
