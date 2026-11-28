from typing import Any, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import NotFound

T = TypeVar("T")


class TenantMixin:
    """Repository mixin: every query goes through the shop filter."""

    def _shop_filter(self, shop_id: str) -> dict[str, str]:
        if not shop_id:
            raise ValueError("shop_id is required")
        return {"shop_id": shop_id}


class TenantRepository(TenantMixin):
    """Shop-scoped helpers. Repositories never commit; services do."""

    model: Any = None
    label: str = "Record"

    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = self._shop_filter(shop_id)["shop_id"]

    def query(self, model: Any = None) -> Select:
        model = model or self.model
        return select(model).filter_by(**self._shop_filter(self.shop_id))

    async def get(self, id_: str, *, model: Any = None, options: tuple = (), lock: bool = False):
        model = model or self.model
        stmt = self.query(model).where(model.id == id_).options(*options)
        if lock:
            stmt = stmt.with_for_update()
        return (await self.db.execute(stmt.execution_options(populate_existing=True))).scalar_one_or_none()

    async def require(self, id_: str, *, model: Any = None, options: tuple = (), lock: bool = False):
        row = await self.get(id_, model=model, options=options, lock=lock)
        if row is None:
            label = self.label if model is None or model is self.model else model.__name__
            raise NotFound(f"{label} not found")
        return row

    def add(self, obj: T) -> T:
        obj.shop_id = self.shop_id
        self.db.add(obj)
        return obj

    async def paginate(self, stmt: Select, page: int, page_size: int, *order_by) -> tuple[list, int]:
        count = select(func.count()).select_from(stmt.order_by(None).subquery())
        total = (await self.db.execute(count)).scalar_one()
        rows = await self.db.execute(stmt.order_by(*order_by).limit(page_size).offset((page - 1) * page_size))
        return list(rows.scalars().unique().all()), total
