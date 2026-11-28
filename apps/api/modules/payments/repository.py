from decimal import Decimal

from sqlalchemy import update

from core.tenant import TenantRepository
from modules.billing.repository import between_days
from modules.customers.models import Customer
from modules.payments.models import Payment


class PaymentRepository(TenantRepository):
    model = Payment
    label = "Payment"

    async def search(self, *, customer_id, mode, start, end, page, page_size):
        stmt = between_days(self.query(), Payment.received_at, start, end)
        if customer_id:
            stmt = stmt.where(Payment.customer_id == customer_id)
        if mode:
            stmt = stmt.where(Payment.mode == mode)
        return await self.paginate(stmt, page, page_size, Payment.received_at.desc(), Payment.id)

    async def reduce_udhar(self, customer_id: str, amount: Decimal) -> bool:
        """False (nothing changed) when the amount is more than the customer owes."""
        stmt = (
            update(Customer)
            .where(Customer.id == customer_id, Customer.shop_id == self.shop_id,
                   Customer.udhar_balance >= amount)
            .values(udhar_balance=Customer.udhar_balance - amount)
            .returning(Customer.udhar_balance)
            .execution_options(synchronize_session=False)
        )
        return (await self.db.execute(stmt)).first() is not None
