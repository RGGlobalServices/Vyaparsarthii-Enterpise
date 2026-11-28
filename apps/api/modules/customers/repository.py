from sqlalchemy import cast, func, literal, null, or_, select, union_all

from core.tenant import TenantRepository
from modules.billing.models import Bill
from modules.customers.models import Customer
from modules.payments.models import Payment


class CustomerRepository(TenantRepository):
    model = Customer
    label = "Customer"

    async def search(self, search: str | None, is_active: bool, page: int, page_size: int):
        stmt = self.query().where(Customer.is_active == is_active)
        if search:
            stmt = stmt.where(or_(
                Customer.name.icontains(search, autoescape=True),
                Customer.phone.icontains(search, autoescape=True),
            ))
        return await self.paginate(stmt, page, page_size, Customer.name, Customer.id)

    async def transactions(self, customer_id: str, page: int, page_size: int) -> tuple[list, int]:
        """Bills and udhar payments, oldest first."""
        bills = select(
            literal("bill").label("type"), Bill.id.label("id"), Bill.billed_at.label("at"),
            Bill.bill_number.label("reference"), Bill.grand_total.label("amount"),
            Bill.amount_paid.label("amount_paid"), Bill.amount_due.label("amount_due"),
            Bill.status.label("status"), Bill.payment_mode.label("payment_mode"), Bill.notes.label("notes"),
        ).where(Bill.shop_id == self.shop_id, Bill.customer_id == customer_id)
        # Typed NULLs: UNION needs both sides to agree on enum and numeric columns.
        payments = select(
            literal("payment"), Payment.id, Payment.received_at, Payment.reference, Payment.amount,
            cast(null(), Bill.amount_paid.type), cast(null(), Bill.amount_due.type),
            cast(null(), Bill.status.type), Payment.mode, Payment.notes,
        ).where(Payment.shop_id == self.shop_id, Payment.customer_id == customer_id)
        rows = union_all(bills, payments).subquery()
        total = (await self.db.execute(select(func.count()).select_from(rows))).scalar_one()
        stmt = select(rows).order_by(rows.c.at, rows.c.id).limit(page_size).offset((page - 1) * page_size)
        return list((await self.db.execute(stmt)).mappings().all()), total
