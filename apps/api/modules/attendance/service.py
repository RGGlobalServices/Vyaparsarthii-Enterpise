from collections import Counter

from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import today
from core.errors import AppError
from modules.attendance.models import Attendance, AttendanceStatus
from modules.attendance.repository import AttendanceRepository
from modules.attendance.schemas import AttendanceUpdate, AttendanceUpsert
from modules.staff.models import Staff


def _check_times(check_in, check_out) -> None:
    # check_out earlier than check_in means an overnight shift; equal would silently count as 0 hours.
    if check_in is not None and check_in == check_out:
        raise AppError("check_out must differ from check_in")


class AttendanceService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.repo = AttendanceRepository(db, shop_id)

    async def _staff(self, staff_id: str, lock: bool = False) -> Staff:
        return await self.repo.require(staff_id, model=Staff, lock=lock)

    async def mark(self, data: AttendanceUpsert) -> Attendance:
        # Locked so a concurrent joining_date change cannot slip between the check and the insert.
        staff = await self._staff(data.staff_id, lock=True)
        if data.date > today():
            raise AppError("Attendance cannot be marked for a future date")
        if data.date < staff.joining_date:
            raise AppError("Attendance cannot be marked before the joining date")
        _check_times(data.check_in, data.check_out)
        row = await self.repo.upsert(data.model_dump())
        await self.db.commit()
        return row

    async def update(self, attendance_id: str, data: AttendanceUpdate) -> Attendance:
        row = await self.repo.require(attendance_id, lock=True)
        for key, value in data.model_dump(exclude_unset=True).items():
            setattr(row, key, value)
        _check_times(row.check_in, row.check_out)
        await self.db.commit()
        return row

    async def search(self, staff_id, month, year, page, page_size):
        if month and not year:
            raise AppError("year is required with month")
        if staff_id:
            await self._staff(staff_id)
        return await self.repo.search(staff_id, month, year, page, page_size)

    async def month_summary(self, staff_id: str, month: int, year: int) -> dict:
        await self._staff(staff_id)
        records = await self.repo.for_staff_month(staff_id, month, year)
        counts = Counter(r.status for r in records)
        return {
            "staff_id": staff_id, "month": month, "year": year, "records": records,
            **{s.value: counts[s] for s in AttendanceStatus},
        }
