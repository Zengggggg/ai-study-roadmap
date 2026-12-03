from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.db.models import DocumentModel


class DocumentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, tenant_id: UUID, document_id: UUID):
        return await self.session.scalar(
            select(DocumentModel).where(
                DocumentModel.tenant_id == tenant_id, DocumentModel.id == document_id
            )
        )

    async def has_indexed_documents(self, tenant_id: UUID) -> bool:
        ready = select(DocumentModel.id).where(
            DocumentModel.tenant_id == tenant_id,
            DocumentModel.status == "ready",
            DocumentModel.content != "",
        )
        return bool(await self.session.scalar(select(ready.exists())))

    async def search(self, tenant_id: UUID, query: str):
        term = f"%{query}%"
        return list(
            await self.session.scalars(
                select(DocumentModel)
                .where(
                    DocumentModel.tenant_id == tenant_id,
                    DocumentModel.status == "ready",
                    or_(DocumentModel.filename.ilike(term), DocumentModel.content.ilike(term)),
                )
                .limit(10)
            )
        )
