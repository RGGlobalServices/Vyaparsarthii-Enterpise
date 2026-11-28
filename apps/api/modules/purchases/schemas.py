from datetime import date, datetime
from decimal import Decimal

from pydantic import Field, computed_field, model_validator

from core.schemas import InModel, MoneyIn, OutModel, PositiveMoney, QtyIn
from modules.billing.models import PaymentMode
from modules.billing.schemas import Id
from modules.purchases.models import PurchasePaymentStatus, PurchaseStatus


class PurchaseItemIn(InModel):
    product_id: Id
    variant_id: Id | None = None
    quantity: QtyIn
    purchase_price: MoneyIn
    mrp: MoneyIn | None = None
    batch_number: str | None = Field(None, min_length=1, max_length=80)  # required on batch products
    mfg_date: date | None = None
    expiry_date: date | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.mfg_date and self.expiry_date and self.mfg_date > self.expiry_date:
            raise ValueError("mfg_date cannot be after expiry_date")
        return self


def _not_credit(mode: PaymentMode | None):
    if mode == PaymentMode.CREDIT:
        raise ValueError("credit is not a way of paying a supplier")


class PurchaseCreate(InModel):
    supplier_id: Id
    bill_number: str = Field(min_length=1, max_length=60)
    bill_date: date
    items: list[PurchaseItemIn] = Field(min_length=1, max_length=200)
    amount_paid: MoneyIn = Decimal("0")
    payment_mode: PaymentMode | None = None  # required when amount_paid > 0
    payment_reference: str | None = Field(None, max_length=120)
    notes: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def _payment(self):
        _not_credit(self.payment_mode)
        if self.amount_paid and self.payment_mode is None:
            raise ValueError("payment_mode is required when amount_paid is above 0")
        return self


class PurchaseUpdate(InModel):
    # Not Optional: these may be omitted, but an explicit null is a 422.
    bill_number: str = Field(None, min_length=1, max_length=60)
    bill_date: date = None
    notes: str | None = Field(None, max_length=500)


class PurchasePaymentCreate(InModel):
    amount: PositiveMoney
    mode: PaymentMode
    reference: str | None = Field(None, max_length=120)

    @model_validator(mode="after")
    def _mode(self):
        _not_credit(self.mode)
        return self


class PurchaseItemOut(OutModel):
    id: str
    product_id: str
    variant_id: str | None
    batch_id: str | None
    quantity: Decimal
    purchase_price: Decimal
    mrp: Decimal | None
    batch_number: str | None
    mfg_date: date | None
    expiry_date: date | None
    total: Decimal


class PurchasePaymentOut(OutModel):
    id: str
    amount: Decimal
    mode: PaymentMode
    reference: str | None
    paid_at: datetime


class PurchaseSummaryOut(OutModel):
    id: str
    supplier_id: str
    bill_number: str
    bill_date: date
    total: Decimal
    amount_paid: Decimal
    payment_status: PurchasePaymentStatus
    status: PurchaseStatus
    notes: str | None
    created_at: datetime

    @computed_field
    @property
    def amount_due(self) -> Decimal:
        # A cancelled purchase has nothing left to pay.
        return Decimal("0.00") if self.status == PurchaseStatus.CANCELLED else self.total - self.amount_paid


class PurchaseOut(PurchaseSummaryOut):
    items: list[PurchaseItemOut]
    payments: list[PurchasePaymentOut]
