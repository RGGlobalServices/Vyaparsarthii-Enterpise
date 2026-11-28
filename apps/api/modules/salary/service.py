from collections.abc import Sequence
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import now, today
from core.db import ZERO
from core.errors import AppError, Conflict
from core.money import money
from modules.advances.models import RepaymentStatus
from modules.attendance.models import Attendance, AttendanceStatus
from modules.attendance.repository import AttendanceRepository, month_bounds
from modules.cashbook.helpers import add_expense_entry
from modules.expenses.models import ExpensePaymentMode
from modules.salary.models import SalaryRecord, SalaryStatus
from modules.salary.repository import SalaryRepository
from modules.salary.schemas import SalaryGenerate
from modules.staff.models import SalaryType, Staff

WORKING_DAYS = 26
PAID_DAYS = (AttendanceStatus.PRESENT, AttendanceStatus.LEAVE, AttendanceStatus.HOLIDAY)
MAX_MONEY = Decimal("9999999999.99")  # Numeric(12, 2)


def _seconds(t) -> int:
    return t.hour * 3600 + t.minute * 60 + t.second


def compute_pay(staff: Staff, records: Sequence[Attendance]) -> tuple[Decimal, Decimal, Decimal]:
    """(days_worked, total_hours, gross) from one month of attendance. 26 working days, fixed.

    Leave and holiday are paid days for monthly/daily staff and add no hours for hourly staff.
    total_hours is only computed for hourly staff.
    """
    days = sum(1 for r in records if r.status in PAID_DAYS)
    hours = ZERO
    if staff.salary_type == SalaryType.MONTHLY:
        gross = staff.monthly_salary * min(days, WORKING_DAYS) / WORKING_DAYS
    elif staff.salary_type == SalaryType.DAILY:
        gross = staff.daily_rate * days
    else:
        present = [r for r in records if r.status == AttendanceStatus.PRESENT]
        missing = sorted(r.date for r in present if r.check_in is None or r.check_out is None)
        if missing:
            raise AppError(
                "Check-in/check-out missing on: " + ", ".join(d.isoformat() for d in missing)
            )
        # modulo one day turns an overnight shift (check_out < check_in) into a positive duration
        seconds = sum((_seconds(r.check_out) - _seconds(r.check_in)) % 86400 for r in present)
        hours = money(Decimal(seconds) / 3600)
        gross = staff.hourly_rate * hours
    gross = money(gross)
    if gross > MAX_MONEY:
        raise AppError("Calculated salary is too large")
    return Decimal(days).quantize(Decimal("0.1")), hours, gross


class SalaryService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.shop_id = shop_id
        self.repo = SalaryRepository(db, shop_id)
        self.attendance = AttendanceRepository(db, shop_id)

    async def search(self, staff_id, month, year, status, page, page_size):
        if staff_id:
            await self.repo.require(staff_id, model=Staff)
        return await self.repo.search(staff_id, month, year, status, page, page_size)

    async def get(self, record_id: str) -> SalaryRecord:
        return await self.repo.require(record_id)

    async def generate(self, staff_id: str, data: SalaryGenerate) -> SalaryRecord:
        # The staff lock serialises concurrent generation for the same person.
        staff = await self.repo.require(staff_id, model=Staff, lock=True)
        first, last = month_bounds(data.month, data.year)
        if first > today():
            raise AppError("Cannot generate salary for a future month")
        record = await self.repo.for_period_locked(staff_id, data.month, data.year)
        if record is not None and record.status != SalaryStatus.DRAFT:
            raise Conflict("Salary for this month is already paid")

        records = await self.attendance.for_staff_month(staff_id, data.month, data.year)
        days, hours, gross = compute_pay(staff, records)
        if data.deductions > gross:
            raise AppError(f"Deductions cannot exceed gross salary ({gross})")
        payable = gross - data.deductions
        advances = money(min(await self.repo.outstanding_advances(staff_id, last), payable))

        if record is None:
            record = self.repo.add(SalaryRecord(
                staff_id=staff_id, month=data.month, year=data.year,
                status=SalaryStatus.DRAFT, payment_mode=None, paid_at=None,
            ))
        record.days_worked = days
        record.total_hours = hours
        record.gross_salary = gross
        record.deductions = money(data.deductions)
        record.advances_deducted = advances
        record.net_salary = max(ZERO, payable - advances)
        record.notes = data.notes
        await self.db.commit()
        return record

    async def mark_paid(self, record_id: str, mode: ExpensePaymentMode) -> SalaryRecord:
        record = await self.repo.require(record_id, lock=True)
        if record.status != SalaryStatus.DRAFT:
            raise Conflict("Salary is already paid")
        staff = await self.repo.require(record.staff_id, model=Staff)
        records = await self.attendance.for_staff_month(record.staff_id, record.month, record.year)
        stale = "Attendance or pay rate changed since generation; regenerate the salary"
        try:
            _, _, gross = compute_pay(staff, records)
        except AppError as exc:
            raise Conflict(f"{stale}. {exc.detail}")
        if gross != record.gross_salary:
            raise Conflict(stale)

        if record.advances_deducted > 0:
            _, last = month_bounds(record.month, record.year)
            advances = await self.repo.lock_open_advances(record.staff_id, last)
            if sum((a.amount - a.repaid_amount for a in advances), ZERO) < record.advances_deducted:
                raise Conflict("Outstanding advances changed since generation; regenerate the salary")
            left = record.advances_deducted
            for advance in sorted(advances, key=lambda a: (a.date, a.created_at, a.id)):
                if left == 0:
                    break
                applied = min(left, advance.amount - advance.repaid_amount)
                advance.repaid_amount += applied
                advance.repayment_status = (
                    RepaymentStatus.FULLY_REPAID if advance.repaid_amount == advance.amount
                    else RepaymentStatus.PARTIAL
                )
                left -= applied

        record.status = SalaryStatus.PAID
        record.payment_mode = mode
        record.paid_at = now()
        # No Expense row: salary cost reaches profit figures through PAID salary records.
        if mode == ExpensePaymentMode.CASH:
            await add_expense_entry(
                self.db, self.shop_id, record.net_salary, record.id,
                f"Salary {record.month:02d}/{record.year} - {staff.name}",
            )
        await self.db.commit()
        return record
