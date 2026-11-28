from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import Field, StringConstraints

from core.schemas import InModel, MoneyIn, OutModel, PositiveMoney
from modules.bank.models import BankTxnType
from modules.billing.schemas import Id

Name = Annotated[str, Field(min_length=1, max_length=160)]
AccountNumber = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9]{4,34}$")]
Ifsc = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z]{4}0[A-Za-z0-9]{6}$")]


class AccountCreate(InModel):
    account_name: Name
    bank_name: Name
    account_number: AccountNumber
    ifsc: Ifsc | None = None
    opening_balance: MoneyIn = Decimal("0")


class AccountUpdate(InModel):
    # Not Optional: these may be omitted, but an explicit null is a 422.
    account_name: Name = None
    bank_name: Name = None
    account_number: AccountNumber = None
    ifsc: Ifsc | None = None


class AccountOut(OutModel):
    id: str
    account_name: str
    bank_name: str
    account_number: str
    ifsc: str | None
    opening_balance: Decimal
    current_balance: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class BankTxnCreate(InModel):
    account_id: Id
    txn_type: BankTxnType  # credit = money into the account
    amount: PositiveMoney
    txn_date: date | None = None  # omitted = today
    description: str = Field(min_length=1, max_length=300)
    reference: str | None = Field(None, max_length=120)


class BankTxnOut(OutModel):
    id: str
    account_id: str
    txn_type: BankTxnType
    amount: Decimal
    balance_after: Decimal  # running balance in the order entries were recorded
    txn_date: date
    description: str
    reference: str | None
    created_at: datetime


class BankBalanceOut(OutModel):
    total_balance: Decimal
    account_count: int
