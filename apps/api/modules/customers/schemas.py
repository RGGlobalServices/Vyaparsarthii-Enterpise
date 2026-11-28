from datetime import datetime
from decimal import Decimal
from typing import Literal

from core.schemas import OutModel
from modules.billing.models import BillStatus, PaymentMode
from modules.suppliers.schemas import PartyCreate, PartyOut, PartyUpdate


class CustomerCreate(PartyCreate):
    pass


class CustomerUpdate(PartyUpdate):
    pass


class CustomerOut(PartyOut):
    udhar_balance: Decimal  # what the customer owes; negative = shop holds credit


class TransactionOut(OutModel):
    type: Literal["bill", "payment"]
    id: str
    at: datetime
    reference: str | None  # bill number, or the payment's reference
    amount: Decimal  # bill grand total, or amount received
    amount_paid: Decimal | None  # bills only
    amount_due: Decimal | None  # bills only: the udhar part
    status: BillStatus | None  # bills only; cancelled bills are listed too
    payment_mode: PaymentMode | None  # null on a split-payment bill
    notes: str | None


class TransactionsOut(OutModel):
    opening_balance: Decimal
    udhar_balance: Decimal
    items: list[TransactionOut]
    total: int
    page: int
    page_size: int
