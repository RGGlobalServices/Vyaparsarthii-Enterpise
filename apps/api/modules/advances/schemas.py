import datetime as dt
from decimal import Decimal

from pydantic import Field, model_validator

from core.schemas import InModel, OutModel, PositiveMoney
from modules.advances.models import RepaymentStatus
from modules.expenses.models import ExpensePaymentMode


class AdvanceCreate(InModel):
    staff_id: str
    amount: PositiveMoney
    date: dt.date
    reason: str | None = Field(default=None, max_length=500)
    payment_mode: ExpensePaymentMode


class AdvanceUpdate(InModel):
    amount: PositiveMoney | None = None
    date: dt.date | None = None
    reason: str | None = Field(default=None, max_length=500)
    payment_mode: ExpensePaymentMode | None = None

    @model_validator(mode="after")
    def _no_null(self):
        for f in ("amount", "date", "payment_mode"):
            if f in self.model_fields_set and getattr(self, f) is None:
                raise ValueError(f"{f} cannot be null")
        return self


class AdvanceOut(OutModel):
    id: str
    staff_id: str
    amount: Decimal
    repaid_amount: Decimal
    date: dt.date
    reason: str | None
    payment_mode: ExpensePaymentMode
    repayment_status: RepaymentStatus
    created_at: dt.datetime
    updated_at: dt.datetime
