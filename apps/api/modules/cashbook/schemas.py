from datetime import date, datetime
from decimal import Decimal

from pydantic import ConfigDict, Field

from core.schemas import InModel, OutModel, PositiveMoney
from modules.cashbook.models import EntrySource, EntryType


class ManualEntryCreate(InModel):
    """Opening cash, owner deposit/withdrawal, bank deposit, correction..."""

    entry_type: EntryType
    amount: PositiveMoney
    description: str = Field(min_length=1, max_length=300)


class CashbookEntryOut(OutModel):
    id: str
    entry_type: EntryType
    amount: Decimal  # always positive; entry_type gives the direction
    balance_after: Decimal
    source: EntrySource
    reference_id: str | None
    description: str
    entry_date: datetime


class CashBalanceOut(OutModel):
    balance: Decimal
    date: date
    today_in: Decimal
    today_out: Decimal


class CashSummaryOut(OutModel):
    """Serialised with the keys "from" and "to"."""

    model_config = ConfigDict(populate_by_name=True)
    from_date: date | None = Field(alias="from")
    to_date: date | None = Field(alias="to")
    opening_balance: Decimal  # balance carried into "from" (0 without "from")
    total_in: Decimal
    total_out: Decimal
    closing_balance: Decimal
