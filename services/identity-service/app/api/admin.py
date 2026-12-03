from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import current_claims, get_session
from app.infrastructure.db.models import UserModel

router = APIRouter(prefix="/api/v1/admin", tags=["admin"])


class UserUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None


def require_admin(claims: dict = Depends(current_claims)) -> dict:
    if "admin" not in claims.get("roles", []):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "admin role required")
    return claims


def payload(user: UserModel) -> dict:
    return {
        "user_id": str(user.id),
        "email": user.email,
        "name": user.display_name,
        "picture": user.picture_url,
        "role": "admin" if "admin" in user.roles else "user",
        "is_active": user.is_active,
        "email_verified": user.email_verified,
        "has_google": user.google_sub is not None,
        "created_at": user.created_at.isoformat(),
        "updated_at": user.updated_at.isoformat(),
    }


@router.get("/users")
async def users(
    _: dict = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> dict:
    rows = list(await session.scalars(select(UserModel).order_by(UserModel.created_at.desc())))
    return {"items": [payload(row) for row in rows], "total": len(rows)}


@router.get("/users/summary")
async def summary(
    _: dict = Depends(require_admin), session: AsyncSession = Depends(get_session)
) -> dict:
    total = int(await session.scalar(select(func.count()).select_from(UserModel)) or 0)
    active = int(
        await session.scalar(
            select(func.count()).select_from(UserModel).where(UserModel.is_active.is_(True))
        )
        or 0
    )
    return {"users_total": total, "users_active": active}


@router.patch("/users/{user_id}")
async def update_user(
    user_id: UUID,
    body: UserUpdate,
    claims: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> dict:
    user = await session.get(UserModel, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    if body.role:
        if body.role not in {"user", "admin"}:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "invalid role")
        user.roles = [body.role]
    if body.is_active is not None:
        if str(user.id) == claims["sub"] and not body.is_active:
            raise HTTPException(status.HTTP_409_CONFLICT, "cannot disable current administrator")
        user.is_active = body.is_active
    user.updated_at = datetime.now(user.updated_at.tzinfo)
    return payload(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_user(
    user_id: UUID,
    claims: dict = Depends(require_admin),
    session: AsyncSession = Depends(get_session),
) -> None:
    if str(user_id) == claims["sub"]:
        raise HTTPException(status.HTTP_409_CONFLICT, "cannot delete current administrator")
    if not await session.get(UserModel, user_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    await session.execute(delete(UserModel).where(UserModel.id == user_id))
