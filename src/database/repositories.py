"""数据访问层 - Repository 模式封装 CRUD"""

from typing import TypeVar, Generic, Type, Optional, Sequence
from datetime import datetime

from sqlalchemy import select, update, delete, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.engine import Base

ModelType = TypeVar("ModelType", bound=Base)


class BaseRepository(Generic[ModelType]):
    """通用仓储基类"""

    def __init__(self, model: Type[ModelType], session: AsyncSession):
        self.model = model
        self.session = session

    async def create(self, **kwargs) -> ModelType:
        """创建记录"""
        obj = self.model(**kwargs)
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def get_by_id(self, id: str) -> Optional[ModelType]:
        """按ID查询"""
        result = await self.session.execute(
            select(self.model).where(self.model.id == id)
        )
        return result.scalar_one_or_none()

    async def get_all(self, limit: int = 100, offset: int = 0) -> Sequence[ModelType]:
        """分页查询全部"""
        result = await self.session.execute(
            select(self.model)
            .where(self.model.is_deleted == False)  # noqa: E712
            .order_by(self.model.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return result.scalars().all()

    async def update(self, id: str, **kwargs) -> Optional[ModelType]:
        """更新记录"""
        kwargs["updated_at"] = datetime.utcnow()
        await self.session.execute(
            update(self.model).where(self.model.id == id).values(**kwargs)
        )
        await self.session.flush()
        return await self.get_by_id(id)

    async def soft_delete(self, id: str) -> bool:
        """软删除"""
        result = await self.session.execute(
            update(self.model)
            .where(self.model.id == id)
            .values(is_deleted=True, updated_at=datetime.utcnow())
        )
        return result.rowcount > 0

    async def count(self, **filters) -> int:
        """计数"""
        query = select(func.count()).select_from(self.model)
        for key, value in filters.items():
            query = query.where(getattr(self.model, key) == value)
        result = await self.session.execute(query)
        return result.scalar()

    async def exists(self, id: str) -> bool:
        """检查是否存在"""
        obj = await self.get_by_id(id)
        return obj is not None
