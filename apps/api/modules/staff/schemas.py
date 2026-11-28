from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, model_validator

from core.schemas import InModel, OutModel, PositiveMoney
from modules.staff.models import SalaryType, StaffRole


class StaffCreate(InModel):
    name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=15)
    role: StaffRole
    salary_type: SalaryType
    monthly_salary: PositiveMoney | None = None
    daily_rate: PositiveMoney | None = None
    hourly_rate: PositiveMoney | None = None
    joining_date: date


class StaffUpdate(InModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=15)
    role: StaffRole | None = None
    salary_type: SalaryType | None = None
    monthly_salary: PositiveMoney | None = None
    daily_rate: PositiveMoney | None = None
    hourly_rate: PositiveMoney | None = None
    joining_date: date | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null(self):
        for f in ("name", "role", "salary_type", "joining_date", "is_active"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"{f} cannot be null")
        return self


class StaffOut(OutModel):
    id: str
    name: str
    phone: str | None
    role: StaffRole
    salary_type: SalaryType
    monthly_salary: Decimal | None
    daily_rate: Decimal | None
    hourly_rate: Decimal | None
    joining_date: date
    is_active: bool
    created_at: datetime
    updated_at: datetime
