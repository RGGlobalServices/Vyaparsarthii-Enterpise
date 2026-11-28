from datetime import datetime
from decimal import Decimal

from pydantic import Field

from core.schemas import InModel, MoneyIn, OutModel
from modules.expenses.models import ExpensePaymentMode
from modules.salary.models import SalaryStatus


class SalaryGenerate(InModel):
    month: int = Field(ge=1, le=12)
    year: int = Field(ge=2000, le=2100)
    deductions: MoneyIn = Decimal("0")
    notes: str | None = Field(default=None, max_length=500)


class SalaryMarkPaid(InModel):
    payment_mode: ExpensePaymentMode


class SalaryOut(OutModel):
    id: str
    staff_id: str
    month: int
    year: int
    days_worked: Decimal
    total_hours: Decimal
    gross_salary: Decimal
    deductions: Decimal
    advances_deducted: Decimal
    net_salary: Decimal
    status: SalaryStatus
    payment_mode: ExpensePaymentMode | None
    paid_at: datetime | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
