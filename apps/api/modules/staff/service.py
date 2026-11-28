from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import AppError
from modules.staff.models import SalaryType, Staff
from modules.staff.repository import StaffRepository
from modules.staff.schemas import StaffCreate, StaffUpdate

RATE_FIELD = {
    SalaryType.MONTHLY: "monthly_salary",
    SalaryType.DAILY: "daily_rate",
    SalaryType.HOURLY: "hourly_rate",
}


def _check_rate(staff: Staff) -> None:
    field = RATE_FIELD[staff.salary_type]
    if not (getattr(staff, field) or 0) > 0:
        raise AppError(f"{field} is required for {staff.salary_type.value} salary")


class StaffService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.repo = StaffRepository(db, shop_id)

    async def list(self, role, is_active, page, page_size):
        return await self.repo.list(role, is_active, page, page_size)

    async def get(self, staff_id: str) -> Staff:
        return await self.repo.require(staff_id)

    async def create(self, data: StaffCreate) -> Staff:
        staff = Staff(**data.model_dump(), is_active=True)
        _check_rate(staff)
        self.repo.add(staff)
        await self.db.flush()
        staff = await self.repo.require(staff.id)  # re-read so money has 2 decimals
        await self.db.commit()
        return staff

    async def update(self, staff_id: str, data: StaffUpdate) -> Staff:
        staff = await self.repo.require(staff_id, lock=True)
        changes = data.model_dump(exclude_unset=True)
        joining = changes.get("joining_date")
        if joining and await self.repo.has_attendance_before(staff_id, joining):
            raise AppError("Attendance exists before this joining date")
        for key, value in changes.items():
            setattr(staff, key, value)
        _check_rate(staff)
        await self.db.flush()
        staff = await self.repo.require(staff_id)
        await self.db.commit()
        return staff

    async def delete(self, staff_id: str) -> None:
        staff = await self.repo.require(staff_id, lock=True)
        staff.is_active = False
        await self.db.commit()
