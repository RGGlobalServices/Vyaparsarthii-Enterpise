from core.tenant import TenantRepository
from modules.billing.repository import check_dates
from modules.purchases.models import Purchase


class PurchaseRepository(TenantRepository):
    model = Purchase
    label = "Purchase"

    async def search(self, *, search, supplier_id, status, payment_status, start, end, page, page_size):
        check_dates(start, end)
        stmt = self.query()
        if search:
            stmt = stmt.where(Purchase.bill_number.icontains(search, autoescape=True))
        if supplier_id:
            stmt = stmt.where(Purchase.supplier_id == supplier_id)
        if status:
            stmt = stmt.where(Purchase.status == status)
        if payment_status:
            stmt = stmt.where(Purchase.payment_status == payment_status)
        if start:
            stmt = stmt.where(Purchase.bill_date >= start)
        if end:
            stmt = stmt.where(Purchase.bill_date <= end)
        return await self.paginate(
            stmt, page, page_size, Purchase.bill_date.desc(), Purchase.created_at.desc(), Purchase.id
        )
