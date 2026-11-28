from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from core.schemas import InModel, MoneyIn, OutModel
from modules.products.schemas import optional_str

PartyName = Annotated[str, Field(min_length=1, max_length=160)]


class PartyCreate(InModel):
    """Contact fields shared by suppliers and customers."""

    name: PartyName
    phone: optional_str(15) = None
    email: optional_str(160) = None
    gstin: optional_str(15) = None
    address: optional_str(500) = None
    opening_balance: MoneyIn = Decimal("0")


class PartyUpdate(InModel):
    name: PartyName = None  # may be omitted, not null
    phone: optional_str(15) = None
    email: optional_str(160) = None
    gstin: optional_str(15) = None
    address: optional_str(500) = None


class PartyOut(OutModel):
    id: str
    name: str
    phone: str | None
    email: str | None
    gstin: str | None
    address: str | None
    opening_balance: Decimal
    is_active: bool
    created_at: datetime
    updated_at: datetime


class SupplierCreate(PartyCreate):
    pass


class SupplierUpdate(PartyUpdate):
    pass


class SupplierOut(PartyOut):
    balance: Decimal  # what the shop owes
