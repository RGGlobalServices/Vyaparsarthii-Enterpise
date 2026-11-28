from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import Conflict
from modules.billing.models import PaymentMode
from modules.cashbook.helpers import add_payment_entry
from modules.customers.models import Customer
from modules.payments.models import Payment
from modules.payments.repository import PaymentRepository
from modules.payments.schemas import PaymentCreate


class PaymentService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = shop_id
        self.repo = PaymentRepository(db, shop_id)

    async def search(self, **filters):
        if filters["customer_id"]:
            await self.repo.require(filters["customer_id"], model=Customer)
        return await self.repo.search(**filters)

    async def get(self, payment_id: str) -> Payment:
        return await self.repo.require(payment_id)

    async def create(self, body: PaymentCreate) -> Payment:
        customer = await self.repo.require(body.customer_id, model=Customer, lock=True)
        if not customer.is_active:
            raise Conflict("This customer is deleted")
        if not await self.repo.reduce_udhar(customer.id, body.amount):
            raise Conflict("Payment is more than the customer owes")
        payment = self.repo.add(Payment(**body.model_dump()))
        await self.db.flush()
        if payment.mode == PaymentMode.CASH:
            await add_payment_entry(
                self.db, self.shop_id, body.amount, payment.id, f"Udhar received from {customer.name}"
            )
        payment = await self.get(payment.id)  # DB-scaled decimals
        await self.db.commit()
        return payment
