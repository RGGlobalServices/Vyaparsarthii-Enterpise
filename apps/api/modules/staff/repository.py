from datetime import date

from sqlalchemy import select

from core.tenant import TenantRepository
from modules.attendance.models import Attendance
from modules.staff.models import Staff, StaffRole


class StaffRepository(TenantRepository):
    model = Staff
    label = "Staff"

    async def list(self, role: StaffRole | None, is_active: bool | None, page: int, page_size: int):
        stmt = self.query()
        if role is not None:
            stmt = stmt.where(Staff.role == role)
        if is_active is not None:
            stmt = stmt.where(Staff.is_active == is_active)
        return await self.paginate(stmt, page, page_size, Staff.name, Staff.id)

    async def has_attendance_before(self, staff_id: str, day: date) -> bool:
        stmt = select(Attendance.id).where(
            Attendance.shop_id == self.shop_id, Attendance.staff_id == staff_id, Attendance.date < day
        )
        return (await self.db.execute(stmt.limit(1))).first() is not None
