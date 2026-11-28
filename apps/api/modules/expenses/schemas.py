from datetime import date, datetime
from decimal import Decimal

from pydantic import Field

from core.schemas import InModel, OutModel, PositiveMoney
from modules.expenses.models import ExpenseCategory, ExpensePaymentMode


class ExpenseCreate(InModel):
    category: ExpenseCategory
    amount: PositiveMoney
    payment_mode: ExpensePaymentMode
    expense_date: date | None = None  # omitted = today
    vendor: str | None = Field(None, max_length=160)
    description: str | None = Field(None, max_length=500)


class ExpenseUpdate(InModel):
    # Not Optional: these may be omitted, but an explicit null is a 422.
    category: ExpenseCategory = None
    amount: PositiveMoney = None
    payment_mode: ExpensePaymentMode = None
    expense_date: date = None
    vendor: str | None = Field(None, max_length=160)
    description: str | None = Field(None, max_length=500)


class ExpenseOut(OutModel):
    id: str
    category: ExpenseCategory
    amount: Decimal
    payment_mode: ExpensePaymentMode
    expense_date: date
    vendor: str | None
    description: str | None
    created_at: datetime
    updated_at: datetime


class CategoryTotal(OutModel):
    category: ExpenseCategory
    amount: Decimal


class MonthSummaryOut(OutModel):
    month: int
    year: int
    total: Decimal
    by_category: list[CategoryTotal]
