from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import today
from core.db import ZERO
from core.money import money
from modules.cashbook.helpers import add_entry
from modules.cashbook.models import CashbookEntry, EntrySource, EntryType
from modules.cashbook.repository import CashbookRepository
from modules.cashbook.schemas import ManualEntryCreate


class CashbookService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = shop_id
        self.repo = CashbookRepository(db, shop_id)

    async def search(self, **filters):
        return await self.repo.search(**filters)

    async def balance(self) -> dict:
        day = today()
        # shortcut: two reads, so an entry committing in between can show in one but not the other.
        movement = await self.repo.day_movement(day)
        return {
            "balance": await self.repo.balance(), "date": day,
            "today_in": money(movement.get(EntryType.IN, ZERO)),
            "today_out": money(movement.get(EntryType.OUT, ZERO)),
        }

    async def summary(self, start, end) -> dict:
        in_before, out_before, total_in, total_out = await self.repo.range_totals(start, end)
        opening = money(in_before - out_before)
        return {
            "from": start, "to": end, "opening_balance": opening, "total_in": money(total_in),
            "total_out": money(total_out), "closing_balance": money(opening + total_in - total_out),
        }

    async def create_manual(self, body: ManualEntryCreate) -> CashbookEntry:
        signed = body.amount if body.entry_type == EntryType.IN else -body.amount
        entry = await add_entry(self.db, self.shop_id, signed, EntrySource.MANUAL, body.description)
        entry = await self.repo.require(entry.id)  # DB-scaled decimals
        await self.db.commit()
        return entry
