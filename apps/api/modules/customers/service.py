from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import Conflict
from modules.customers.models import Customer
from modules.customers.repository import CustomerRepository
from modules.customers.schemas import CustomerCreate, CustomerUpdate


class CustomerService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.repo = CustomerRepository(db, shop_id)

    async def search(self, search, is_active, page, page_size):
        return await self.repo.search(search, is_active, page, page_size)

    async def get(self, customer_id: str) -> Customer:
        return await self.repo.require(customer_id)

    async def create(self, body: CustomerCreate) -> Customer:
        customer = self.repo.add(Customer(**body.model_dump(), udhar_balance=body.opening_balance))
        await self.db.flush()
        customer = await self.repo.require(customer.id)  # re-read so money has 2 decimals
        await self.db.commit()
        return customer

    async def update(self, customer_id: str, body: CustomerUpdate) -> Customer:
        customer = await self.repo.require(customer_id, lock=True)
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(customer, field, value)
        await self.db.flush()
        customer = await self.repo.require(customer_id)
        await self.db.commit()
        return customer

    async def delete(self, customer_id: str) -> None:
        # The lock makes a concurrent balance change finish before (and be seen by) this check.
        customer = await self.repo.require(customer_id, lock=True)
        if customer.udhar_balance != 0:
            raise Conflict("Settle the outstanding balance before deleting this customer")
        customer.is_active = False
        await self.db.commit()

    async def transactions(self, customer_id: str, page: int, page_size: int) -> dict:
        customer = await self.get(customer_id)
        items, total = await self.repo.transactions(customer.id, page, page_size)
        return {
            "opening_balance": customer.opening_balance, "udhar_balance": customer.udhar_balance,
            "items": items, "total": total, "page": page, "page_size": page_size,
        }
