from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import today
from core.db import ZERO
from core.errors import AppError, Conflict
from modules.advances.models import Advance, RepaymentStatus
from modules.advances.repository import AdvanceRepository
from modules.advances.schemas import AdvanceCreate, AdvanceUpdate
from modules.cashbook.helpers import add_expense_entry
from modules.expenses.models import ExpensePaymentMode
from modules.staff.models import Staff


def _check_date(day: date) -> None:
    if day > today():
        raise AppError("Advance date cannot be in the future")


class AdvanceService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = shop_id
        self.repo = AdvanceRepository(db, shop_id)

    async def _cash(self, mode: ExpensePaymentMode, amount: Decimal, advance_id: str, what: str) -> None:
        """amount positive = cash handed out; negative reverses it. Non-cash modes are ignored."""
        if mode == ExpensePaymentMode.CASH:
            await add_expense_entry(self.db, self.shop_id, amount, advance_id, what)

    async def search(self, staff_id, status, page, page_size):
        if staff_id:
            await self.repo.require(staff_id, model=Staff)
        return await self.repo.search(staff_id, status, page, page_size)

    async def get(self, advance_id: str) -> Advance:
        return await self.repo.require(advance_id)

    async def create(self, data: AdvanceCreate) -> Advance:
        staff = await self.repo.require(data.staff_id, model=Staff)
        _check_date(data.date)
        advance = self.repo.add(Advance(
            **data.model_dump(), repaid_amount=ZERO, repayment_status=RepaymentStatus.PENDING
        ))
        await self.db.flush()
        await self._cash(advance.payment_mode, advance.amount, advance.id, f"Advance to {staff.name}")
        advance = await self.repo.require(advance.id)  # re-read so money has 2 decimals
        await self.db.commit()
        return advance

    async def update(self, advance_id: str, data: AdvanceUpdate) -> Advance:
        advance = await self.repo.require(advance_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        if "date" in changes:
            _check_date(changes["date"])
        old_amount, old_mode = advance.amount, advance.payment_mode
        amount = changes.get("amount", old_amount)
        mode = changes.get("payment_mode", old_mode)
        money_changed = (amount, mode) != (old_amount, old_mode)
        if money_changed and advance.repaid_amount > 0:
            raise Conflict("Amount and payment mode cannot change after repayment has started")
        for key, value in changes.items():
            setattr(advance, key, value)
        if money_changed:
            await self._cash(old_mode, -old_amount, advance.id, "Advance corrected: reversal")
            await self._cash(mode, amount, advance.id, "Advance corrected: new amount")
        await self.db.flush()
        advance = await self.repo.require(advance_id)
        await self.db.commit()
        return advance

    async def delete(self, advance_id: str) -> None:
        advance = await self.repo.require(advance_id, lock=True)
        if advance.repaid_amount > 0:
            raise Conflict("An advance with repayments cannot be deleted")
        await self._cash(advance.payment_mode, -advance.amount, advance.id, "Advance deleted: reversal")
        await self.db.delete(advance)
        await self.db.commit()
