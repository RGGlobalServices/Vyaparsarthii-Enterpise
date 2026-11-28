from datetime import date
from decimal import Decimal
from enum import Enum

from sqlalchemy import BigInteger, Boolean, Date, ForeignKey, Identity, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from core.db import ZERO, Base, Money, TenantModel, pg_enum


class BankTxnType(str, Enum):
    CREDIT = "credit"  # money into the account
    DEBIT = "debit"


class BankAccount(Base, TenantModel):
    __tablename__ = "bank_accounts"
    __table_args__ = (UniqueConstraint("shop_id", "account_number"),)
    account_name: Mapped[str] = mapped_column(String(160))
    bank_name: Mapped[str] = mapped_column(String(160))
    account_number: Mapped[str] = mapped_column(String(34))
    ifsc: Mapped[str | None] = mapped_column(String(11))
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    current_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class BankTransaction(Base, TenantModel):
    __tablename__ = "bank_transactions"
    __table_args__ = (Index(None, "shop_id", "account_id", "txn_date"),)
    seq: Mapped[int] = mapped_column(BigInteger, Identity())
    account_id: Mapped[str] = mapped_column(ForeignKey("bank_accounts.id", ondelete="RESTRICT"))
    txn_type: Mapped[BankTxnType] = mapped_column(pg_enum(BankTxnType))
    amount: Mapped[Decimal] = mapped_column(Money)
    balance_after: Mapped[Decimal] = mapped_column(Money)
    txn_date: Mapped[date] = mapped_column(Date)
    description: Mapped[str] = mapped_column(String(300))
    reference: Mapped[str | None] = mapped_column(String(120))
