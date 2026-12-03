from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import UserModel
from app.infrastructure.repositories.users import UserRepository


async def by_email(session: AsyncSession, email: str) -> UserModel | None:
    return await UserRepository(session).by_email(email)
