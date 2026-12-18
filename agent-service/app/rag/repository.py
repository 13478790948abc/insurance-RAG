from sqlalchemy.ext.asyncio import AsyncSession
from .models import ParentChunk
from sqlalchemy import delete, select

class ParentChunkRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    def add_all(self, parent_chunks: list[ParentChunk]):
        self.session.add_all(parent_chunks)

    async def delete_by_product(self, product_id: int):
        await self.session.execute(
            delete(ParentChunk).where(ParentChunk.product_id == product_id)
        )

    async def query_by_ids(self, ids: list[str]):
        # SELECT * FROM parent_chunks WHERE id IN (1, 2, 3)
        result = await self.session.scalars(
            select(ParentChunk).where(ParentChunk.id.in_(ids))
        )

        return result.all()