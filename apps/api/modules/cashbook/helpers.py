"""The only way cash moves. Call inside the caller's transaction; these never commit."""
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.models import Shop
from modules.cashbook.models import CashbookEntry, EntrySource, EntryType


async def add_entry(
    db: AsyncSession, shop_id: str, amount: Decimal, source: EntrySource,
    description: str, reference_id: str | None = None,
) -> CashbookEntry | None:
    """amount is signed: positive = cash in, negative = cash out. Zero is a no-op."""
    if amount == 0:
        return None
    # The row lock taken by this UPDATE serialises concurrent entries, so balance_after is exact.
    balance = (await db.execute(
        update(Shop).where(Shop.id == shop_id)
        .values(cash_balance=Shop.cash_balance + amount)
        .returning(Shop.cash_balance)
        .execution_options(synchronize_session=False)
    )).scalar_one()
    entry = CashbookEntry(
        shop_id=shop_id, entry_type=EntryType.IN if amount > 0 else EntryType.OUT, amount=abs(amount),
        balance_after=balance, source=source, reference_id=reference_id, description=description[:300],
    )
    db.add(entry)
    await db.flush()
    return entry


async def add_bill_entry(db, shop_id, amount, bill_id, description):
    """Cash received on a bill. Negative reverses it."""
    return await add_entry(db, shop_id, amount, EntrySource.BILL, description, bill_id)


async def add_payment_entry(db, shop_id, amount, payment_id, description):
    """Udhar cash received (positive). Supplier cash paid is negative."""
    return await add_entry(db, shop_id, amount, EntrySource.PAYMENT, description, payment_id)


async def add_expense_entry(db, shop_id, amount, reference_id, description):
    """Money going out: pass the amount as positive. Negative reverses it."""
    return await add_entry(db, shop_id, -amount, EntrySource.EXPENSE, description, reference_id)
