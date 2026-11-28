from datetime import date

from sqlalchemy import func, select

from core.tenant import TenantRepository
from modules.billing.repository import check_dates
from modules.expenses.models import Expense


class ExpenseRepository(TenantRepository):
    model = Expense
    label = "Expense"

    async def search(self, *, category, payment_mode, start, end, page, page_size):
        check_dates(start, end)
        stmt = self.query()
        if category:
            stmt = stmt.where(Expense.category == category)
        if payment_mode:
            stmt = stmt.where(Expense.payment_mode == payment_mode)
        if start:
            stmt = stmt.where(Expense.expense_date >= start)
        if end:
            stmt = stmt.where(Expense.expense_date <= end)
        return await self.paginate(
            stmt, page, page_size, Expense.expense_date.desc(), Expense.created_at.desc(), Expense.id
        )

    async def totals_by_category(self, start: date, end: date) -> list:
        stmt = (
            select(Expense.category, func.sum(Expense.amount).label("amount"))
            .where(Expense.shop_id == self.shop_id, Expense.expense_date.between(start, end))
            .group_by(Expense.category)
            .order_by(func.sum(Expense.amount).desc(), Expense.category)
        )
        return list((await self.db.execute(stmt)).all())
