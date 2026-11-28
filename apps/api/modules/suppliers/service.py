from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import Conflict
from modules.suppliers.models import Supplier
from modules.suppliers.repository import SupplierRepository
from modules.suppliers.schemas import SupplierCreate, SupplierUpdate


class SupplierService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.repo = SupplierRepository(db, shop_id)

    async def search(self, search, is_active, page, page_size):
        return await self.repo.search(search, is_active, page, page_size)

    async def get(self, supplier_id: str) -> Supplier:
        return await self.repo.require(supplier_id)

    async def create(self, body: SupplierCreate) -> Supplier:
        supplier = self.repo.add(Supplier(**body.model_dump(), balance=body.opening_balance))
        await self.db.flush()
        supplier = await self.repo.require(supplier.id)  # re-read so money has 2 decimals
        await self.db.commit()
        return supplier

    async def update(self, supplier_id: str, body: SupplierUpdate) -> Supplier:
        supplier = await self.repo.require(supplier_id, lock=True)
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(supplier, field, value)
        await self.db.flush()
        supplier = await self.repo.require(supplier_id)
        await self.db.commit()
        return supplier

    async def delete(self, supplier_id: str) -> None:
        # The lock makes a concurrent balance change finish before (and be seen by) this check.
        supplier = await self.repo.require(supplier_id, lock=True)
        if supplier.balance != 0:
            raise Conflict("Settle the outstanding balance before deleting this supplier")
        supplier.is_active = False
        await self.db.commit()
