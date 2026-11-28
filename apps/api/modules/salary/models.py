from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.db import ZERO, Base, Money, TenantModel, pg_enum
from modules.expenses.models import ExpensePaymentMode


class SalaryStatus(str, Enum):
    DRAFT = "draft"
    PAID = "paid"


class SalaryRecord(Base, TenantModel):
    __tablename__ = "salary_records"
    __table_args__ = (
        UniqueConstraint("shop_id", "staff_id", "month", "year"),
        Index(None, "shop_id", "year", "month"),
        CheckConstraint("month BETWEEN 1 AND 12", name="month_range"),
    )
    staff_id: Mapped[str] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"))
    month: Mapped[int]
    year: Mapped[int]
    days_worked: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    total_hours: Mapped[Decimal] = mapped_column(Numeric(7, 2), default=ZERO)
    gross_salary: Mapped[Decimal] = mapped_column(Money)
    deductions: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    advances_deducted: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    net_salary: Mapped[Decimal] = mapped_column(Money)
    status: Mapped[SalaryStatus] = mapped_column(pg_enum(SalaryStatus), default=SalaryStatus.DRAFT)
    payment_mode: Mapped[ExpensePaymentMode | None] = mapped_column(pg_enum(ExpensePaymentMode))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(String(500))
