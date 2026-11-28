import datetime as dt
from decimal import Decimal
from enum import Enum

from sqlalchemy import CheckConstraint, Date, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import ZERO, Base, Money, TenantModel, pg_enum
from modules.expenses.models import ExpensePaymentMode


class RepaymentStatus(str, Enum):
    PENDING = "pending"
    PARTIAL = "partial"
    FULLY_REPAID = "fully_repaid"


class Advance(Base, TenantModel):
    __tablename__ = "advances"
    __table_args__ = (
        Index(None, "shop_id", "staff_id", "repayment_status"),
        CheckConstraint("repaid_amount >= 0 AND repaid_amount <= amount", name="repaid_range"),
    )
    staff_id: Mapped[str] = mapped_column(ForeignKey("staff.id", ondelete="RESTRICT"))
    amount: Mapped[Decimal] = mapped_column(Money)
    repaid_amount: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    date: Mapped[dt.date] = mapped_column(Date)
    reason: Mapped[str | None] = mapped_column(String(500))
    payment_mode: Mapped[ExpensePaymentMode] = mapped_column(pg_enum(ExpensePaymentMode))
    repayment_status: Mapped[RepaymentStatus] = mapped_column(pg_enum(RepaymentStatus), default=RepaymentStatus.PENDING)
