from datetime import date
from decimal import Decimal

from sqlalchemy import Select, func, or_, select, update

from core.clock import day_bounds
from core.errors import AppError, Conflict, NotFound
from core.tenant import TenantRepository
from modules.billing.models import Bill, BillPayment, BillStatus
from modules.products.models import Product, ProductBatch, ProductVariant
from modules.products.repository import MAX_QTY


def check_dates(start: date | None, end: date | None) -> None:
    # The year guard keeps day_bounds from overflowing into a 500.
    if any(d is not None and not 1900 <= d.year <= 9000 for d in (start, end)):
        raise AppError("Date is out of range")
    if start and end and start > end:
        raise AppError("'from' must be on or before 'to'")


def between_days(stmt: Select, column, start: date | None, end: date | None) -> Select:
    """Filter a timestamptz column by inclusive IST business dates."""
    check_dates(start, end)
    if start:
        stmt = stmt.where(column >= day_bounds(start)[0])
    if end:
        stmt = stmt.where(column < day_bounds(end)[1])
    return stmt


class StockRepository(TenantRepository):
    """Stock locking and movement, shared by billing and purchases.

    Lock order: products, then variants, then batches, each sorted by id.
    """

    model = Product
    label = "Product"

    async def _lock(self, model, *where) -> dict:
        stmt = self.query(model).where(*where).order_by(model.id).with_for_update()
        rows = await self.db.execute(stmt.execution_options(populate_existing=True))
        return {r.id: r for r in rows.scalars().all()}

    async def lock_lines(self, lines, *, fifo: bool = False) -> tuple[dict, dict, dict]:
        """Lock and validate every product/variant/batch named by objects with *_id attributes.

        With fifo=True all in-stock batches of the products are locked too.
        """
        product_ids = {i.product_id for i in lines}
        variant_ids = {i.variant_id for i in lines if i.variant_id}
        batch_ids = {b for i in lines if (b := getattr(i, "batch_id", None))}
        products = await self._lock(Product, Product.id.in_(product_ids))
        variants = await self._lock(ProductVariant, ProductVariant.id.in_(variant_ids)) if variant_ids else {}
        wanted = ProductBatch.id.in_(batch_ids)
        if fifo:
            tracked = [p.id for p in products.values() if p.track_batches]
            wanted = or_(wanted, ProductBatch.product_id.in_(tracked) & (ProductBatch.quantity > 0))
        batches = await self._lock(ProductBatch, wanted) if fifo or batch_ids else {}
        for line in lines:
            product = products.get(line.product_id)
            if product is None:
                raise NotFound("Product not found")
            if line.variant_id:
                variant = variants.get(line.variant_id)
                if variant is None or variant.product_id != product.id:
                    raise NotFound("Variant not found")
            batch_id = getattr(line, "batch_id", None)
            if batch_id:
                batch = batches.get(batch_id)
                if batch is None or batch.product_id != product.id or batch.variant_id != line.variant_id:
                    raise NotFound("Batch not found")
        return products, variants, batches

    @staticmethod
    def check_sellable(product: Product, variant: ProductVariant | None) -> None:
        if not product.is_active or (variant is not None and not variant.is_active):
            raise Conflict(f"{product.name} is inactive")
        if product.has_variants != (variant is not None):
            raise AppError(
                f"variant_id is {'required' if product.has_variants else 'not allowed'} for {product.name}"
            )

    async def _shift(self, model, row_id: str, delta: Decimal) -> bool:
        column = model.quantity if model is ProductBatch else model.stock
        stmt = (
            update(model)
            .where(model.id == row_id, model.shop_id == self.shop_id,
                   column + delta >= 0, column + delta <= MAX_QTY)
            .values({column.key: column + delta})
            .returning(column)
            .execution_options(synchronize_session=False)
        )
        return (await self.db.execute(stmt)).first() is not None

    async def move(self, product_id, variant_id, batch_id, delta: Decimal, error: str) -> None:
        """Apply delta to the product and its variant/batch. Raising rolls the whole request back."""
        for model, row_id in ((Product, product_id), (ProductVariant, variant_id), (ProductBatch, batch_id)):
            if row_id and not await self._shift(model, row_id, delta):
                raise Conflict(error)


class BillRepository(TenantRepository):
    model = Bill
    label = "Bill"

    async def search(self, *, search, customer_id, status, payment_mode, start, end, page, page_size):
        stmt = between_days(self.query(), Bill.billed_at, start, end)
        if search:
            stmt = stmt.where(Bill.bill_number.icontains(search, autoescape=True))
        if customer_id:
            stmt = stmt.where(Bill.customer_id == customer_id)
        if status:
            stmt = stmt.where(Bill.status == status)
        if payment_mode:
            stmt = stmt.where(Bill.payment_mode == payment_mode)
        return await self.paginate(stmt, page, page_size, Bill.billed_at.desc(), Bill.bill_number.desc())

    async def next_number(self, prefix: str) -> str:
        """Gapless per-shop series; the advisory lock is held until commit."""
        await self.db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"billno:{self.shop_id}"))))
        # shortcut: string max works up to 999999 bills per shop per financial year; widen the padding then.
        stmt = select(func.max(Bill.bill_number)).where(
            Bill.shop_id == self.shop_id, Bill.bill_number.startswith(prefix, autoescape=True)
        )
        last = (await self.db.execute(stmt)).scalar_one()
        return f"{prefix}{int(last.removeprefix(prefix)) + 1 if last else 1:06d}"

    async def day_totals(self, day: date):
        where = [Bill.shop_id == self.shop_id, Bill.status == BillStatus.COMPLETED]
        lo, hi = day_bounds(day)
        where += [Bill.billed_at >= lo, Bill.billed_at < hi]
        totals = (await self.db.execute(
            select(func.count(Bill.id), func.coalesce(func.sum(Bill.grand_total), 0)).where(*where)
        )).one()
        by_mode = await self.db.execute(
            select(BillPayment.mode, func.sum(BillPayment.amount))
            .join(Bill, (Bill.id == BillPayment.bill_id) & (Bill.shop_id == self.shop_id))
            .where(BillPayment.shop_id == self.shop_id, *where)
            .group_by(BillPayment.mode)
        )
        return totals, dict(by_mode.all())
