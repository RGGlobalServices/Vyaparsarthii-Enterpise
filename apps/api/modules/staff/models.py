from datetime import date
from decimal import Decimal
from enum import Enum

from sqlalchemy import Boolean, Date, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base, Money, TenantModel, pg_enum


class StaffRole(str, Enum):
    OWNER = "owner"
    MANAGER = "manager"
    CASHIER = "cashier"
    SALESPERSON = "salesperson"
    HELPER = "helper"


class SalaryType(str, Enum):
    MONTHLY = "monthly"
    DAILY = "daily"
    HOURLY = "hourly"


class Staff(Base, TenantModel):
    __tablename__ = "staff"
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(15))
    role: Mapped[StaffRole] = mapped_column(pg_enum(StaffRole))
    salary_type: Mapped[SalaryType] = mapped_column(pg_enum(SalaryType))
    monthly_salary: Mapped[Decimal | None] = mapped_column(Money)
    daily_rate: Mapped[Decimal | None] = mapped_column(Money)
    hourly_rate: Mapped[Decimal | None] = mapped_column(Money)
    joining_date: Mapped[date] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
