from datetime import date
from decimal import Decimal

from sqlalchemy import func, select

from core.tenant import TenantRepository
from modules.advances.models import Advance
from modules.salary.models import SalaryRecord, SalaryStatus


class SalaryRepository(TenantRepository):
    model = SalaryRecord
    label = "Salary record"

    async def search(
        self, staff_id: str | None, month: int | None, year: int | None, status: SalaryStatus | None,
        page: int, page_size: int,
    ):
        stmt = self.query()
        filters = {"staff_id": staff_id, "month": month, "year": year, "status": status}
        stmt = stmt.filter_by(**{k: v for k, v in filters.items() if v is not None})
        return await self.paginate(
            stmt, page, page_size, SalaryRecord.year.desc(), SalaryRecord.month.desc(),
            SalaryRecord.created_at.desc(), SalaryRecord.id,
        )

    async def for_period_locked(self, staff_id: str, month: int, year: int) -> SalaryRecord | None:
        stmt = (
            self.query()
            .where(SalaryRecord.staff_id == staff_id, SalaryRecord.month == month, SalaryRecord.year == year)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def outstanding_advances(self, staff_id: str, upto: date) -> Decimal:
        stmt = select(func.coalesce(func.sum(Advance.amount - Advance.repaid_amount), 0)).where(
            Advance.shop_id == self.shop_id, Advance.staff_id == staff_id, Advance.date <= upto
        )
        return (await self.db.execute(stmt)).scalar_one()

    async def lock_open_advances(self, staff_id: str, upto: date) -> list[Advance]:
        """Locked in id order (deadlock safety); the caller decides the order of application."""
        stmt = (
            self.query(Advance)
            .where(Advance.staff_id == staff_id, Advance.date <= upto, Advance.repaid_amount < Advance.amount)
            .order_by(Advance.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return list((await self.db.execute(stmt)).scalars().all())
