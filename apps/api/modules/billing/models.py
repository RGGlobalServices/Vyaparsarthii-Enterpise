from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import ZERO, Base, Money, Qty, TenantModel, pg_enum


class PaymentMode(str, Enum):
    CASH = "cash"
    UPI = "upi"
    CARD = "card"
    BANK_TRANSFER = "bank_transfer"
    CHEQUE = "cheque"
    CREDIT = "credit"


class BillStatus(str, Enum):
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class Bill(Base, TenantModel):
    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("shop_id", "bill_number"),
        Index(None, "shop_id", "billed_at"),
        Index(None, "shop_id", "customer_id"),
        Index(None, "shop_id", "status"),
    )
    bill_number: Mapped[str] = mapped_column(String(30))
    customer_id: Mapped[str | None] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    status: Mapped[BillStatus] = mapped_column(pg_enum(BillStatus), default=BillStatus.COMPLETED)
    payment_mode: Mapped[PaymentMode | None] = mapped_column(pg_enum(PaymentMode))  # None = split
    subtotal: Mapped[Decimal] = mapped_column(Money)  # price x qty, before discount, GST incl.
    discount_total: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    taxable_amount: Mapped[Decimal] = mapped_column(Money)
    cgst_total: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    sgst_total: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    tax_total: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    round_off: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    grand_total: Mapped[Decimal] = mapped_column(Money)
    amount_paid: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    amount_due: Mapped[Decimal] = mapped_column(Money, default=ZERO)  # the credit (udhar) part
    notes: Mapped[str | None] = mapped_column(String(500))
    billed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    items: Mapped[list["BillItem"]] = relationship(cascade="all, delete-orphan", order_by="BillItem.line_no")
    payments: Mapped[list["BillPayment"]] = relationship(cascade="all, delete-orphan")


class BillItem(Base, TenantModel):
    """One row per (product, variant, batch). A FIFO sale spanning batches makes several rows."""

    __tablename__ = "bill_items"
    bill_id: Mapped[str] = mapped_column(ForeignKey("bills.id", ondelete="CASCADE"), index=True)
    line_no: Mapped[int] = mapped_column(default=0)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    variant_id: Mapped[str | None] = mapped_column(ForeignKey("product_variants.id", ondelete="RESTRICT"))
    batch_id: Mapped[str | None] = mapped_column(ForeignKey("product_batches.id", ondelete="RESTRICT"))
    product_name: Mapped[str] = mapped_column(String(200))
    hsn_code: Mapped[str | None] = mapped_column(String(12))
    quantity: Mapped[Decimal] = mapped_column(Qty)
    selling_price: Mapped[Decimal] = mapped_column(Money)
    discount: Mapped[Decimal] = mapped_column(Money, default=ZERO)  # amount off this row
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    taxable_amount: Mapped[Decimal] = mapped_column(Money)
    cgst: Mapped[Decimal] = mapped_column(Money)
    sgst: Mapped[Decimal] = mapped_column(Money)
    total: Mapped[Decimal] = mapped_column(Money)
    cost_price: Mapped[Decimal] = mapped_column(Money, default=ZERO)  # unit cost snapshot for profit


class BillPayment(Base, TenantModel):
    __tablename__ = "bill_payments"
    bill_id: Mapped[str] = mapped_column(ForeignKey("bills.id", ondelete="CASCADE"), index=True)
    mode: Mapped[PaymentMode] = mapped_column(pg_enum(PaymentMode))
    amount: Mapped[Decimal] = mapped_column(Money)
    reference: Mapped[str | None] = mapped_column(String(120))
