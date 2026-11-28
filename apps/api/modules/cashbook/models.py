from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import BigInteger, DateTime, Identity, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base, Money, TenantModel, pg_enum


class EntrySource(str, Enum):
    BILL = "bill"
    PAYMENT = "payment"
    EXPENSE = "expense"
    MANUAL = "manual"


class EntryType(str, Enum):
    IN = "in"
    OUT = "out"


class CashbookEntry(Base, TenantModel):
    """Append-only cash ledger. Corrections are new reversing entries, never edits."""

    __tablename__ = "cashbook_entries"
    __table_args__ = (Index(None, "shop_id", "entry_date"), Index(None, "shop_id", "seq"))
    seq: Mapped[int] = mapped_column(BigInteger, Identity())
    entry_type: Mapped[EntryType] = mapped_column(pg_enum(EntryType))
    amount: Mapped[Decimal] = mapped_column(Money)
    balance_after: Mapped[Decimal] = mapped_column(Money)
    source: Mapped[EntrySource] = mapped_column(pg_enum(EntrySource))
    reference_id: Mapped[str | None] = mapped_column(String(36))
    description: Mapped[str] = mapped_column(String(300))
    entry_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
