from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import BookingModel


class BookingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(self, tenant_id: UUID) -> list[BookingModel]:
        return list(
            await self.session.scalars(
                select(BookingModel)
                .where(BookingModel.tenant_id == tenant_id)
                .order_by(BookingModel.starts_at)
            )
        )

    async def has_conflict(
        self, tenant_id: UUID, resource_id: str, starts_at: datetime, ends_at: datetime
    ) -> bool:
        row = await self.session.scalar(
            select(BookingModel.id).where(
                BookingModel.tenant_id == tenant_id,
                BookingModel.resource_id == resource_id,
                BookingModel.status == "confirmed",
                BookingModel.starts_at < ends_at,
                BookingModel.ends_at > starts_at,
            )
        )
        return row is not None

    async def get(self, tenant_id: UUID, booking_id: UUID) -> BookingModel | None:
        return await self.session.scalar(
            select(BookingModel).where(
                BookingModel.tenant_id == tenant_id, BookingModel.id == booking_id
            )
        )
