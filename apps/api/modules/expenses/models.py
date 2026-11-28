from datetime import date
from decimal import Decimal
from enum import Enum

from sqlalchemy import Date, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base, Money, TenantModel, pg_enum


class ExpenseCategory(str, Enum):
    RENT = "rent"
    SALARY = "salary"
    ELECTRICITY = "electricity"
    WATER = "water"
    INTERNET = "internet"
    MAINTENANCE = "maintenance"
    PURCHASE = "purchase"
    TRANSPORT = "transport"
    MARKETING = "marketing"
    MISC = "misc"


class ExpensePaymentMode(str, Enum):
    CASH = "cash"
    UPI = "upi"
    CARD = "card"
    BANK_TRANSFER = "bank_transfer"
    CHEQUE = "cheque"


class Expense(Base, TenantModel):
    __tablename__ = "expenses"
    __table_args__ = (Index(None, "shop_id", "expense_date"),)
    category: Mapped[ExpenseCategory] = mapped_column(pg_enum(ExpenseCategory))
    amount: Mapped[Decimal] = mapped_column(Money)
    payment_mode: Mapped[ExpensePaymentMode] = mapped_column(pg_enum(ExpensePaymentMode))
    expense_date: Mapped[date] = mapped_column(Date)
    vendor: Mapped[str | None] = mapped_column(String(160))
    description: Mapped[str | None] = mapped_column(String(500))
