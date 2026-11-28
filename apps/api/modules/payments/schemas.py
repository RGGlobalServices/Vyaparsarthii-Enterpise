from datetime import datetime
from decimal import Decimal

from pydantic import Field, field_validator

from core.schemas import InModel, OutModel, PositiveMoney
from modules.billing.models import PaymentMode
from modules.billing.schemas import Id


class PaymentCreate(InModel):
    customer_id: Id
    amount: PositiveMoney
    mode: PaymentMode
    reference: str | None = Field(None, max_length=120)
    notes: str | None = Field(None, max_length=500)

    @field_validator("mode")
    @classmethod
    def _not_credit(cls, mode):
        if mode == PaymentMode.CREDIT:
            raise ValueError("credit is not a way of receiving money")
        return mode


class PaymentOut(OutModel):
    id: str
    customer_id: str
    amount: Decimal
    mode: PaymentMode
    reference: str | None
    notes: str | None
    received_at: datetime
