from datetime import date
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from core.clock import today
from core.db import ZERO
from core.errors import AppError, Conflict
from core.money import money
from modules.billing.models import PaymentMode
from modules.billing.repository import StockRepository
from modules.billing.service import MAX_MONEY
from modules.cashbook.helpers import add_payment_entry
from modules.products.models import ProductBatch
from modules.purchases.models import (
    Purchase,
    PurchaseItem,
    PurchasePayment,
    PurchasePaymentStatus,
    PurchaseStatus,
)
from modules.purchases.repository import PurchaseRepository
from modules.purchases.schemas import PurchaseCreate, PurchasePaymentCreate, PurchaseUpdate
from modules.suppliers.models import Supplier

FULL = (selectinload(Purchase.items), selectinload(Purchase.payments))


def _check_bill_date(day: date) -> None:
    if day.year < 1900 or day > today():
        raise AppError("bill_date is out of range")


def payment_status(total: Decimal, paid: Decimal) -> PurchasePaymentStatus:
    if paid >= total:
        return PurchasePaymentStatus.PAID
    return PurchasePaymentStatus.PARTIAL if paid else PurchasePaymentStatus.UNPAID


class PurchaseService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = shop_id
        self.repo = PurchaseRepository(db, shop_id)
        self.stock = StockRepository(db, shop_id)

    async def search(self, **filters):
        if filters["supplier_id"]:
            await self.repo.require(filters["supplier_id"], model=Supplier)
        return await self.repo.search(**filters)

    async def get(self, purchase_id: str) -> Purchase:
        return await self.repo.require(purchase_id, options=FULL)

    async def _add_balance(self, supplier_id: str, delta: Decimal) -> None:
        """Caller holds the supplier lock. A non-zero balance must stay visible, so this reactivates."""
        await self.db.execute(
            update(Supplier)
            .where(Supplier.id == supplier_id, Supplier.shop_id == self.shop_id)
            .values(balance=Supplier.balance + delta, is_active=True)
            .execution_options(synchronize_session=False)
        )

    async def _pay(self, purchase: Purchase, payment: PurchasePayment) -> None:
        if payment.mode == PaymentMode.CASH:
            await add_payment_entry(
                self.db, self.shop_id, -payment.amount, payment.id,
                f"Supplier payment, purchase {purchase.bill_number}",
            )

    async def create(self, body: PurchaseCreate) -> Purchase:
        _check_bill_date(body.bill_date)
        products, variants, _ = await self.stock.lock_lines(body.items)
        items = []
        for line in body.items:
            product = products[line.product_id]
            variant = variants.get(line.variant_id)
            self.stock.check_sellable(product, variant)
            batch = None
            if product.track_batches:
                if not line.batch_number:
                    raise AppError(f"batch_number is required for {product.name}")
                # Each purchase line is its own batch, so cancelling takes back exactly what it added.
                batch = self.repo.add(ProductBatch(
                    product_id=product.id, variant_id=line.variant_id, batch_number=line.batch_number,
                    mfg_date=line.mfg_date, expiry_date=line.expiry_date, quantity=line.quantity,
                    purchase_price=line.purchase_price, mrp=line.mrp,
                ))
                await self.db.flush()
            elif line.batch_number or line.mfg_date or line.expiry_date:
                raise AppError(f"{product.name} does not track batches")
            await self.stock.move(product.id, line.variant_id, None, line.quantity, "Stock is too large")
            # Latest cost becomes the catalogue cost (used for profit on non-batch sales).
            (variant or product).purchase_price = line.purchase_price
            total = money(line.purchase_price * line.quantity)
            if total > MAX_MONEY:
                raise AppError("Purchase amount is too large")
            items.append(PurchaseItem(
                shop_id=self.shop_id, **line.model_dump(), batch_id=batch.id if batch else None, total=total
            ))
        total = sum((i.total for i in items), ZERO)
        if total > MAX_MONEY:
            raise AppError("Purchase amount is too large")
        if body.amount_paid > total:
            raise AppError(f"amount_paid cannot exceed the purchase total ({total})")

        supplier = await self.repo.require(body.supplier_id, model=Supplier, lock=True)
        if not supplier.is_active:
            raise Conflict("This supplier is deleted")
        payments = []
        if body.amount_paid:
            payments.append(PurchasePayment(
                shop_id=self.shop_id, amount=body.amount_paid, mode=body.payment_mode,
                reference=body.payment_reference,
            ))
        purchase = self.repo.add(Purchase(
            supplier_id=supplier.id, bill_number=body.bill_number, bill_date=body.bill_date,
            total=total, amount_paid=body.amount_paid,
            payment_status=payment_status(total, body.amount_paid), status=PurchaseStatus.ACTIVE,
            notes=body.notes, items=items, payments=payments,
        ))
        await self.db.flush()  # a repeated supplier bill number fails here (409)
        await self._add_balance(supplier.id, total - body.amount_paid)
        for payment in payments:
            await self._pay(purchase, payment)
        purchase = await self.get(purchase.id)
        await self.db.commit()
        return purchase

    async def update(self, purchase_id: str, body: PurchaseUpdate) -> Purchase:
        purchase = await self.repo.require(purchase_id, lock=True)
        # The supplier ledger dates a cancellation by updated_at, so a cancelled row must not change.
        if purchase.status != PurchaseStatus.ACTIVE:
            raise Conflict("Purchase is cancelled")
        changes = body.model_dump(exclude_unset=True)
        if "bill_date" in changes:
            _check_bill_date(changes["bill_date"])
        for field, value in changes.items():
            setattr(purchase, field, value)
        await self.db.flush()  # a repeated supplier bill number fails here (409)
        purchase = await self.get(purchase_id)
        await self.db.commit()
        return purchase

    async def add_payment(self, purchase_id: str, body: PurchasePaymentCreate) -> Purchase:
        purchase = await self.repo.require(purchase_id, lock=True)
        if purchase.status != PurchaseStatus.ACTIVE:
            raise Conflict("Purchase is cancelled")
        due = purchase.total - purchase.amount_paid
        if body.amount > due:
            raise Conflict(f"Only {due} is due on this purchase")
        await self.repo.require(purchase.supplier_id, model=Supplier, lock=True)
        payment = self.repo.add(PurchasePayment(purchase_id=purchase.id, **body.model_dump()))
        purchase.amount_paid += body.amount  # safe: the purchase row is locked
        purchase.payment_status = payment_status(purchase.total, purchase.amount_paid)
        await self.db.flush()
        await self._add_balance(purchase.supplier_id, -body.amount)
        await self._pay(purchase, payment)
        purchase = await self.get(purchase_id)
        await self.db.commit()
        return purchase

    async def cancel(self, purchase_id: str) -> Purchase:
        """Takes the stock back and drops the charge. Money already paid stays with the supplier
        (their balance goes down by the full total), so the cashbook is not reversed."""
        purchase = await self.repo.require(purchase_id, options=FULL, lock=True)
        if purchase.status != PurchaseStatus.ACTIVE:
            raise Conflict("Purchase is already cancelled")
        await self.stock.lock_lines(purchase.items)
        for item in purchase.items:
            await self.stock.move(
                item.product_id, item.variant_id, item.batch_id, -item.quantity,
                "Cannot cancel: some of this stock has already been sold",
            )
        await self.repo.require(purchase.supplier_id, model=Supplier, lock=True)
        await self._add_balance(purchase.supplier_id, -purchase.total)
        purchase.status = PurchaseStatus.CANCELLED
        await self.db.flush()
        purchase = await self.get(purchase_id)
        await self.db.commit()
        return purchase
