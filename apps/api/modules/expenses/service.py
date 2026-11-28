from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import today
from core.db import ZERO
from core.errors import AppError
from core.money import money
from modules.attendance.repository import month_bounds
from modules.cashbook.helpers import add_expense_entry
from modules.expenses.models import Expense, ExpensePaymentMode
from modules.expenses.repository import ExpenseRepository
from modules.expenses.schemas import ExpenseCreate, ExpenseUpdate


def _check_date(day) -> None:
    if day.year < 1900 or day > today():
        raise AppError("expense_date is out of range")


class ExpenseService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = shop_id
        self.repo = ExpenseRepository(db, shop_id)

    async def _cash(self, mode: ExpensePaymentMode, amount: Decimal, expense_id: str, what: str) -> None:
        """amount positive = cash spent; negative reverses it. Non-cash modes are ignored."""
        if mode == ExpensePaymentMode.CASH:
            await add_expense_entry(self.db, self.shop_id, amount, expense_id, what)

    async def search(self, **filters):
        return await self.repo.search(**filters)

    async def get(self, expense_id: str) -> Expense:
        return await self.repo.require(expense_id)

    async def month_summary(self, month: int, year: int) -> dict:
        rows = await self.repo.totals_by_category(*month_bounds(month, year))
        return {
            "month": month, "year": year, "total": money(sum((r.amount for r in rows), ZERO)),
            "by_category": rows,
        }

    async def create(self, body: ExpenseCreate) -> Expense:
        data = body.model_dump()
        data["expense_date"] = body.expense_date or today()
        _check_date(data["expense_date"])
        expense = self.repo.add(Expense(**data))
        await self.db.flush()
        await self._cash(expense.payment_mode, body.amount, expense.id, f"Expense: {body.category.value}")
        expense = await self.get(expense.id)  # DB-scaled decimals
        await self.db.commit()
        return expense

    async def update(self, expense_id: str, body: ExpenseUpdate) -> Expense:
        expense = await self.repo.require(expense_id, lock=True)
        changes = body.model_dump(exclude_unset=True)
        if "expense_date" in changes:
            _check_date(changes["expense_date"])
        old_amount, old_mode = expense.amount, expense.payment_mode
        for field, value in changes.items():
            setattr(expense, field, value)
        if (expense.amount, expense.payment_mode) != (old_amount, old_mode):
            await self._cash(old_mode, -old_amount, expense.id, "Expense corrected: reversal")
            await self._cash(expense.payment_mode, expense.amount, expense.id, "Expense corrected: new amount")
        await self.db.flush()
        expense = await self.get(expense_id)
        await self.db.commit()
        return expense

    async def delete(self, expense_id: str) -> None:
        expense = await self.repo.require(expense_id, lock=True)
        await self._cash(expense.payment_mode, -expense.amount, expense.id, "Expense deleted: reversal")
        await self.db.delete(expense)
        await self.db.commit()
