from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.clock import today
from core.db import ZERO
from core.errors import AppError, Conflict
from core.money import money, split_inclusive_gst
from modules.billing.models import Bill, BillItem, BillPayment, BillStatus, PaymentMode
from modules.billing.repository import BillRepository, StockRepository
from modules.billing.schemas import BillCreate
from modules.cashbook.helpers import add_bill_entry
from modules.customers.models import Customer

FULL = (selectinload(Bill.items), selectinload(Bill.payments))
MAX_MONEY = Decimal("9999999999.99")  # Numeric(12, 2)


def financial_year(day: date) -> str:
    """April to March, e.g. 2026-11-28 -> '2627'."""
    start = day.year if day.month >= 4 else day.year - 1
    return f"{start % 100:02d}{(start + 1) % 100:02d}"


def line_rows(price: Decimal, discount: Decimal, quantities: list[Decimal]) -> list[tuple]:
    """Split one request line over batches into (quantity, gross, discount) rows.

    Rounding cumulative amounts keeps every row non-negative and the sums exact.
    """
    gross = money(price * sum(quantities))
    if discount > gross:
        raise AppError(f"Discount {discount} is more than the line amount {gross}")
    rows, taken, done_gross, done_discount = [], Decimal("0"), ZERO, ZERO
    for quantity in quantities:
        taken += quantity
        upto = money(price * taken)
        off = money(discount * upto / gross) if gross else ZERO
        rows.append((quantity, upto - done_gross, off - done_discount))
        done_gross, done_discount = upto, off
    return rows


class BillingService:
    def __init__(self, db: AsyncSession, shop_id: str, user_id: str):
        self.db = db
        self.shop_id = shop_id
        self.user_id = user_id
        self.repo = BillRepository(db, shop_id)
        self.stock = StockRepository(db, shop_id)

    async def search(self, **filters):
        if filters["customer_id"]:
            await self.repo.require(filters["customer_id"], model=Customer)
        return await self.repo.search(**filters)

    async def get(self, bill_id: str) -> Bill:
        return await self.repo.require(bill_id, options=FULL)

    async def today_summary(self) -> dict:
        day = today()
        (count, total), by_mode = await self.repo.day_totals(day)
        return {
            "date": day, "bill_count": count, "total_sales": money(total),
            "by_mode": {m.value: money(by_mode.get(m, ZERO)) for m in PaymentMode},
        }

    async def _items(self, body: BillCreate) -> list[BillItem]:
        """Price each line, pick batches and take the stock."""
        products, variants, batches = await self.stock.lock_lines(body.items, fifo=True)
        left = {b.id: b.quantity for b in batches.values()}
        day = today()
        order = sorted(
            batches.values(), key=lambda b: (b.expiry_date or date.max, b.created_at, b.id)
        )
        per_line: list[list[BillItem]] = [[] for _ in body.items]
        # Lines that name a batch go first so automatic picking cannot use up their stock.
        for index, line in sorted(enumerate(body.items), key=lambda e: e[1].batch_id is None):
            product = products[line.product_id]
            variant = variants.get(line.variant_id)
            self.stock.check_sellable(product, variant)
            short = f"Not enough stock for {product.name}"
            if line.batch_id and not product.track_batches:
                raise AppError(f"{product.name} does not track batches")
            if not product.track_batches:
                picks = [(None, line.quantity)]
            else:
                candidates = [batches[line.batch_id]] if line.batch_id else [
                    b for b in order
                    if b.product_id == product.id and b.variant_id == line.variant_id
                    and (b.expiry_date is None or b.expiry_date >= day)
                ]
                if line.batch_id and candidates[0].expiry_date and candidates[0].expiry_date < day:
                    raise Conflict(f"Batch {candidates[0].batch_number} of {product.name} has expired")
                picks, needed = [], line.quantity
                for batch in candidates:
                    take = min(needed, left[batch.id])
                    if take > 0:
                        picks.append((batch, take))
                        left[batch.id] -= take
                        needed -= take
                    if not needed:
                        break
                if needed:
                    raise Conflict(f"{short} in unexpired batches")
            price = line.selling_price
            if price is None:
                price = product.selling_price
                if variant is not None and variant.selling_price is not None:
                    price = variant.selling_price
            if money(price * line.quantity) > MAX_MONEY:
                raise AppError("Bill amount is too large")
            for (batch, _), (quantity, gross, discount) in zip(
                picks, line_rows(price, line.discount, [q for _, q in picks])
            ):
                batch_id = batch.id if batch else None
                await self.stock.move(product.id, line.variant_id, batch_id, -quantity, short)
                cost = product.purchase_price
                if batch is not None:
                    cost = batch.purchase_price
                elif variant is not None and variant.purchase_price is not None:
                    cost = variant.purchase_price
                total = gross - discount
                taxable, cgst, sgst = split_inclusive_gst(total, product.gst_rate)
                per_line[index].append(BillItem(
                    shop_id=self.shop_id, product_id=product.id, variant_id=line.variant_id,
                    batch_id=batch_id, product_name=product.name, hsn_code=product.hsn_code,
                    quantity=quantity, selling_price=money(price), discount=discount,
                    gst_rate=product.gst_rate, taxable_amount=taxable, cgst=cgst, sgst=sgst,
                    total=total, cost_price=cost,
                ))
        items = [item for rows in per_line for item in rows]
        for line_no, item in enumerate(items, 1):
            item.line_no = line_no
        return items

    async def create(self, body: BillCreate) -> Bill:
        items = await self._items(body)
        net = sum((i.total for i in items), ZERO)
        discount = sum((i.discount for i in items), ZERO)
        grand = money(net.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        if max(net + discount, grand) > MAX_MONEY:
            raise AppError("Bill amount is too large")

        if body.payments is None:
            payments = [BillPayment(shop_id=self.shop_id, mode=body.payment_mode, amount=grand)]
        else:
            paid = sum((p.amount for p in body.payments), ZERO)
            if paid != grand:
                raise AppError(f"Payments add up to {money(paid)} but the bill total is {grand}")
            payments = [BillPayment(shop_id=self.shop_id, **p.model_dump()) for p in body.payments]
        modes = {p.mode for p in payments}
        due = sum((p.amount for p in payments if p.mode == PaymentMode.CREDIT), ZERO)
        cash = sum((p.amount for p in payments if p.mode == PaymentMode.CASH), ZERO)
        if PaymentMode.CREDIT in modes and not body.customer_id:
            raise AppError("A customer is required for a credit bill")

        number = await self.repo.next_number(f"INV-{financial_year(today())}-")
        if body.customer_id:
            customer = await self.repo.require(body.customer_id, model=Customer, lock=True)
            if not customer.is_active:
                raise Conflict("This customer is deleted")
            if due:
                await self._add_udhar(customer.id, due)

        bill = self.repo.add(Bill(
            bill_number=number, customer_id=body.customer_id, created_by=self.user_id,
            status=BillStatus.COMPLETED, payment_mode=modes.pop() if len(modes) == 1 else None,
            subtotal=net + discount, discount_total=discount,
            taxable_amount=sum((i.taxable_amount for i in items), ZERO),
            cgst_total=sum((i.cgst for i in items), ZERO),
            sgst_total=sum((i.sgst for i in items), ZERO),
            tax_total=sum((i.cgst + i.sgst for i in items), ZERO),
            round_off=grand - net, grand_total=grand, amount_paid=grand - due, amount_due=due,
            notes=body.notes, items=items, payments=payments,
        ))
        await self.db.flush()
        await add_bill_entry(self.db, self.shop_id, cash, bill.id, f"Bill {number}")
        bill = await self.get(bill.id)  # DB-scaled decimals
        await self.db.commit()
        return bill

    async def _add_udhar(self, customer_id: str, delta: Decimal) -> None:
        """Caller holds the customer lock. A non-zero balance must stay visible, so this reactivates."""
        await self.db.execute(
            update(Customer)
            .where(Customer.id == customer_id, Customer.shop_id == self.shop_id)
            .values(udhar_balance=Customer.udhar_balance + delta, is_active=True)
            .execution_options(synchronize_session=False)
        )

    async def cancel(self, bill_id: str) -> Bill:
        bill = await self.repo.require(bill_id, options=FULL, lock=True)
        if bill.status != BillStatus.COMPLETED:
            raise Conflict("Bill is already cancelled")
        await self.stock.lock_lines(bill.items)
        for item in bill.items:
            await self.stock.move(item.product_id, item.variant_id, item.batch_id, item.quantity,
                                  f"Cannot return stock for {item.product_name}")
        if bill.amount_due:
            await self.repo.require(bill.customer_id, model=Customer, lock=True)
            await self._add_udhar(bill.customer_id, -bill.amount_due)
        bill.status = BillStatus.CANCELLED
        bill.cancelled_at = func.now()
        cash = sum((p.amount for p in bill.payments if p.mode == PaymentMode.CASH), ZERO)
        await add_bill_entry(self.db, self.shop_id, -cash, bill.id, f"Cancelled bill {bill.bill_number}")
        await self.db.flush()
        bill = await self.get(bill_id)
        await self.db.commit()
        return bill
