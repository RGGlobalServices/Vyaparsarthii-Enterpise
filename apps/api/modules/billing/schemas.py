from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import Field, model_validator

from core.schemas import InModel, MoneyIn, OutModel, PositiveMoney, QtyIn
from modules.billing.models import BillStatus, PaymentMode

Id = Annotated[str, Field(min_length=1, max_length=36)]


class BillItemIn(InModel):
    product_id: Id
    variant_id: Id | None = None
    batch_id: Id | None = None  # omitted on a batch product = first-expiry-first-out
    quantity: QtyIn
    selling_price: MoneyIn | None = None  # GST-inclusive unit price; omitted = catalogue price
    discount: MoneyIn = Decimal("0")  # amount off the whole line


class BillPaymentIn(InModel):
    mode: PaymentMode
    amount: PositiveMoney
    reference: str | None = Field(None, max_length=120)


class BillCreate(InModel):
    items: list[BillItemIn] = Field(min_length=1, max_length=200)
    customer_id: Id | None = None
    payment_mode: PaymentMode | None = None
    payments: list[BillPaymentIn] | None = Field(None, min_length=1, max_length=10)
    notes: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def _one_payment_style(self):
        if (self.payment_mode is None) == (self.payments is None):
            raise ValueError("Provide exactly one of payment_mode or payments")
        return self


class BillItemOut(OutModel):
    id: str
    line_no: int
    product_id: str
    variant_id: str | None
    batch_id: str | None
    product_name: str
    hsn_code: str | None
    quantity: Decimal
    selling_price: Decimal
    discount: Decimal
    gst_rate: Decimal
    taxable_amount: Decimal
    cgst: Decimal
    sgst: Decimal
    total: Decimal
    cost_price: Decimal


class BillPaymentOut(OutModel):
    id: str
    mode: PaymentMode
    amount: Decimal
    reference: str | None


class BillSummaryOut(OutModel):
    id: str
    bill_number: str
    customer_id: str | None
    status: BillStatus
    payment_mode: PaymentMode | None  # null = split payment
    subtotal: Decimal
    discount_total: Decimal
    taxable_amount: Decimal
    cgst_total: Decimal
    sgst_total: Decimal
    tax_total: Decimal
    round_off: Decimal
    grand_total: Decimal
    amount_paid: Decimal
    amount_due: Decimal
    notes: str | None
    billed_at: datetime
    cancelled_at: datetime | None


class BillOut(BillSummaryOut):
    items: list[BillItemOut]
    payments: list[BillPaymentOut]


class PaymentModeTotals(OutModel):
    cash: Decimal
    upi: Decimal
    card: Decimal
    bank_transfer: Decimal
    cheque: Decimal
    credit: Decimal


class TodaySummaryOut(OutModel):
    date: date
    bill_count: int
    total_sales: Decimal
    by_mode: PaymentModeTotals
