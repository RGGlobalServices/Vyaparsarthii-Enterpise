from datetime import date

from sqlalchemy import func, select, true

from core.clock import day_bounds
from core.tenant import TenantRepository
from modules.auth.models import Shop
from modules.billing.repository import between_days, check_dates
from modules.cashbook.models import CashbookEntry, EntryType


class CashbookRepository(TenantRepository):
    model = CashbookEntry
    label = "Cashbook entry"

    async def search(self, *, entry_type, source, start, end, page, page_size):
        stmt = between_days(self.query(), CashbookEntry.entry_date, start, end)
        if entry_type:
            stmt = stmt.where(CashbookEntry.entry_type == entry_type)
        if source:
            stmt = stmt.where(CashbookEntry.source == source)
        # seq, not entry_date: it is the order in which balance_after was computed.
        return await self.paginate(stmt, page, page_size, CashbookEntry.seq.desc())

    async def balance(self):
        stmt = select(Shop.cash_balance).where(Shop.id == self.shop_id)
        return (await self.db.execute(stmt)).scalar_one()

    async def day_movement(self, day: date) -> dict:
        lo, hi = day_bounds(day)
        stmt = (
            select(CashbookEntry.entry_type, func.sum(CashbookEntry.amount))
            .where(CashbookEntry.shop_id == self.shop_id,
                   CashbookEntry.entry_date >= lo, CashbookEntry.entry_date < hi)
            .group_by(CashbookEntry.entry_type)
        )
        return dict((await self.db.execute(stmt)).all())

    async def range_totals(self, start: date | None, end: date | None):
        """(in before start, out before start, in within range, out within range), one snapshot."""
        check_dates(start, end)
        within = CashbookEntry.entry_date >= day_bounds(start)[0] if start else true()

        def total(entry_type, when):
            amount = func.sum(CashbookEntry.amount).filter(CashbookEntry.entry_type == entry_type, when)
            return func.coalesce(amount, 0)

        before = ~within
        stmt = select(
            total(EntryType.IN, before), total(EntryType.OUT, before),
            total(EntryType.IN, within), total(EntryType.OUT, within),
        ).where(CashbookEntry.shop_id == self.shop_id)
        if end:
            stmt = stmt.where(CashbookEntry.entry_date < day_bounds(end)[1])
        return (await self.db.execute(stmt)).one()
