from pwdlib import PasswordHash
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidCredentialsError
from app.domain.policies import default_roles
from app.infrastructure.db.models import UserModel
from app.infrastructure.repositories.users import UserRepository

passwords = PasswordHash.recommended()


async def register(
    session: AsyncSession, email: str, password: str, display_name: str
) -> UserModel:
    repository = UserRepository(session)
    if await repository.by_email(email):
        raise ValueError("email is already registered")
    return await repository.add(
        UserModel(
            email=email.lower(),
            display_name=display_name,
            password_hash=passwords.hash(password),
            roles=default_roles(),
        )
    )


async def authenticate(session: AsyncSession, email: str, password: str) -> UserModel:
    user = await UserRepository(session).by_email(email)
    if not user or not user.is_active or not passwords.verify(password, user.password_hash):
        raise InvalidCredentialsError
    return user
