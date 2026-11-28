"""Read-only aggregates for reports and the dashboard.

Definitions: sales/COGS/GST count completed bills by billed_at (IST days). Expenses count by expense_date,
without the "purchase" category (stock cost reaches profit through COGS). Salary cost is gross minus
deductions of PAID records by paid_at: recovered advances are salary too, they create no Expense row.
Every table in every query is filtered by shop_id.
"""
from datetime import date

from sqlalchemy import String, cast, func, null, select, union_all

from core.clock import day_bounds
from core.tenant import TenantRepository
from modules.auth.models import Shop
from modules.billing.models import Bill, BillItem, BillStatus
from modules.customers.models import Customer
from modules.expenses.models import Expense, ExpenseCategory
from modules.payments.models import Payment
from modules.products.models import Product, ProductBatch, ProductVariant
from modules.purchases.models import Purchase, PurchasePayment, PurchaseStatus
from modules.salary.models import SalaryRecord, SalaryStatus


def _sum(expr):
    return func.coalesce(func.sum(expr), 0)


class ReportRepository(TenantRepository):
    def _sold(self, start: date, end: date) -> tuple:
        lo, hi = day_bounds(start, end)
        return (Bill.shop_id == self.shop_id, Bill.status == BillStatus.COMPLETED,
                Bill.billed_at >= lo, Bill.billed_at < hi)

    def _items(self, start: date, end: date, *columns):
        return (
            select(*columns)
            .select_from(BillItem)
            .join(Bill, (Bill.id == BillItem.bill_id) & (Bill.shop_id == self.shop_id))
            .where(BillItem.shop_id == self.shop_id, *self._sold(start, end))
        )

    async def _scalar(self, stmt):
        return (await self.db.execute(stmt)).scalar_one()

    async def _all(self, stmt) -> list:
        return list((await self.db.execute(stmt)).all())

    # profit and loss

    async def sales_totals(self, start: date, end: date):
        stmt = select(
            _sum(Bill.grand_total).label("sales"), _sum(Bill.cgst_total + Bill.sgst_total).label("gst"),
            _sum(Bill.round_off).label("round_off"),
        ).where(*self._sold(start, end))
        return (await self.db.execute(stmt)).one()

    async def cogs(self, start: date, end: date):
        return await self._scalar(self._items(start, end, _sum(BillItem.cost_price * BillItem.quantity)))

    async def expenses_by_category(self, start: date, end: date) -> list:
        return await self._all(
            select(Expense.category, func.sum(Expense.amount).label("amount"))
            .where(Expense.shop_id == self.shop_id, Expense.category != ExpenseCategory.PURCHASE,
                   Expense.expense_date.between(start, end))
            .group_by(Expense.category)
            .order_by(Expense.category)
        )

    async def salary_cost(self, start: date, end: date):
        lo, hi = day_bounds(start, end)
        return await self._scalar(
            select(_sum(SalaryRecord.gross_salary - SalaryRecord.deductions)).where(
                SalaryRecord.shop_id == self.shop_id, SalaryRecord.status == SalaryStatus.PAID,
                SalaryRecord.paid_at >= lo, SalaryRecord.paid_at < hi,
            )
        )

    # stock valuation

    def _stock_rows(self):
        """One row per place stock is held: batch, else variant, else product."""
        def row(quantity, cost, price, variant_id=None, batch_id=None, size=None, color=None, number=None):
            def col(value, name):
                return (cast(null(), String) if value is None else value).label(name)
            return (
                Product.id.label("product_id"), col(variant_id, "variant_id"), col(batch_id, "batch_id"),
                Product.name.label("product_name"), col(size, "size"), col(color, "color"),
                col(number, "batch_number"), Product.unit.label("unit"), quantity.label("quantity"),
                cost.label("cost_price"), price.label("selling_price"),
                func.round(quantity * cost, 2).label("cost_value"),
                func.round(quantity * price, 2).label("selling_value"),
            )

        shop = self.shop_id
        variant_price = func.coalesce(ProductVariant.selling_price, Product.selling_price)
        batches = (
            select(*row(
                ProductBatch.quantity, ProductBatch.purchase_price, variant_price,
                ProductBatch.variant_id, ProductBatch.id, ProductVariant.size, ProductVariant.color,
                ProductBatch.batch_number,
            ))
            .select_from(ProductBatch)
            .join(Product, (Product.id == ProductBatch.product_id) & (Product.shop_id == shop))
            .outerjoin(ProductVariant,
                       (ProductVariant.id == ProductBatch.variant_id) & (ProductVariant.shop_id == shop))
            .where(ProductBatch.shop_id == shop, ProductBatch.quantity > 0)
        )
        variants = (
            select(*row(
                ProductVariant.stock, func.coalesce(ProductVariant.purchase_price, Product.purchase_price),
                variant_price, ProductVariant.id, None, ProductVariant.size, ProductVariant.color,
            ))
            .select_from(ProductVariant)
            .join(Product, (Product.id == ProductVariant.product_id) & (Product.shop_id == shop))
            .where(ProductVariant.shop_id == shop, ProductVariant.stock > 0, ~Product.track_batches)
        )
        plain = select(*row(Product.stock, Product.purchase_price, Product.selling_price)).where(
            Product.shop_id == shop, Product.stock > 0, ~Product.track_batches, ~Product.has_variants
        )
        return union_all(batches, variants, plain).subquery()

    async def valuation(self, page: int, page_size: int):
        s = self._stock_rows()
        totals = (await self.db.execute(select(
            func.count().label("total"), _sum(s.c.cost_value).label("cost"),
            _sum(s.c.selling_value).label("selling"),
        ).select_from(s))).one()
        order = (s.c.product_name, s.c.product_id, s.c.variant_id, s.c.batch_id)
        rows = await self._all(select(s).order_by(*order).limit(page_size).offset((page - 1) * page_size))
        return rows, totals

    # ledgers
    # shortcut: a ledger loads the party's whole history to carry the balance forward; sum the part before
    # "from" in SQL if one party ever reaches many thousands of rows.

    async def customer_bills(self, customer_id: str) -> list[Bill]:
        stmt = self.query(Bill).where(Bill.customer_id == customer_id, Bill.amount_due > 0)
        return list((await self.db.execute(stmt)).scalars().all())

    async def customer_payments(self, customer_id: str) -> list[Payment]:
        stmt = self.query(Payment).where(Payment.customer_id == customer_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def supplier_purchases(self, supplier_id: str) -> list[Purchase]:
        stmt = self.query(Purchase).where(Purchase.supplier_id == supplier_id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def supplier_payments(self, supplier_id: str) -> list[PurchasePayment]:
        stmt = (
            self.query(PurchasePayment)
            .join(Purchase, (Purchase.id == PurchasePayment.purchase_id) & (Purchase.shop_id == self.shop_id))
            .where(Purchase.supplier_id == supplier_id)
        )
        return list((await self.db.execute(stmt)).scalars().all())

    # GST

    async def gst_grouped(self, start: date, end: date, key) -> list:
        stmt = self._items(
            start, end, key, func.sum(BillItem.taxable_amount).label("taxable_amount"),
            func.sum(BillItem.cgst).label("cgst"), func.sum(BillItem.sgst).label("sgst"),
        )
        return await self._all(stmt.group_by(key).order_by(key))

    # dashboard

    async def purchase_total(self, start: date, end: date):
        return await self._scalar(select(_sum(Purchase.total)).where(
            Purchase.shop_id == self.shop_id, Purchase.status == PurchaseStatus.ACTIVE,
            Purchase.bill_date.between(start, end),
        ))

    async def cash_and_udhar(self):
        udhar = select(_sum(Customer.udhar_balance)).where(
            Customer.shop_id == self.shop_id, Customer.udhar_balance > 0
        )
        stmt = select(Shop.cash_balance, udhar.scalar_subquery()).where(Shop.id == self.shop_id)
        return (await self.db.execute(stmt)).one()

    async def low_stock(self, limit: int) -> list:
        return await self._all(
            select(Product.id.label("product_id"), Product.name, Product.stock, Product.min_stock)
            .where(Product.shop_id == self.shop_id, Product.is_active, Product.min_stock > 0,
                   Product.stock <= Product.min_stock)
            .order_by(Product.stock - Product.min_stock, Product.name, Product.id)
            .limit(limit)
        )

    async def top_products(self, start: date, end: date, limit: int) -> list:
        revenue = func.sum(BillItem.total)
        stmt = self._items(
            start, end, BillItem.product_id, func.max(BillItem.product_name).label("name"),
            func.sum(BillItem.quantity).label("quantity"), revenue.label("revenue"),
        )
        return await self._all(
            stmt.group_by(BillItem.product_id).order_by(revenue.desc(), BillItem.product_id).limit(limit)
        )
