import calendar
from datetime import date

from sqlalchemy import extract, func
from sqlalchemy.dialects.postgresql import insert

from core.tenant import TenantRepository
from modules.attendance.models import Attendance


def month_bounds(month: int, year: int) -> tuple[date, date]:
    """First and last day of a calendar month."""
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


class AttendanceRepository(TenantRepository):
    model = Attendance
    label = "Attendance"

    async def upsert(self, values: dict) -> Attendance:
        stmt = insert(Attendance).values(shop_id=self.shop_id, **values)
        replaced = {k: stmt.excluded[k] for k in ("status", "check_in", "check_out", "notes")}
        stmt = stmt.on_conflict_do_update(
            index_elements=["shop_id", "staff_id", "date"], set_={**replaced, "updated_at": func.now()}
        ).returning(Attendance)
        return (await self.db.execute(stmt, execution_options={"populate_existing": True})).scalar_one()

    async def search(self, staff_id: str | None, month: int | None, year: int | None, page: int, page_size: int):
        stmt = self.query()
        if staff_id:
            stmt = stmt.where(Attendance.staff_id == staff_id)
        if month:
            stmt = stmt.where(Attendance.date.between(*month_bounds(month, year)))
        elif year:
            stmt = stmt.where(extract("year", Attendance.date) == year)
        return await self.paginate(stmt, page, page_size, Attendance.date.desc(), Attendance.staff_id)

    async def for_staff_month(self, staff_id: str, month: int, year: int) -> list[Attendance]:
        stmt = (
            self.query()
            .where(Attendance.staff_id == staff_id, Attendance.date.between(*month_bounds(month, year)))
            .order_by(Attendance.date)
            .execution_options(populate_existing=True)
        )
        return list((await self.db.execute(stmt)).scalars().all())
