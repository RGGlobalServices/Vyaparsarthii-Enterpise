from datetime import date, datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import Date, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import ZERO, Base, Money, Qty, TenantModel, pg_enum
from modules.billing.models import PaymentMode


class PurchasePaymentStatus(str, Enum):
    PAID = "paid"
    PARTIAL = "partial"
    UNPAID = "unpaid"


class PurchaseStatus(str, Enum):
    ACTIVE = "active"
    CANCELLED = "cancelled"


class Purchase(Base, TenantModel):
    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("shop_id", "supplier_id", "bill_number"),
        Index(None, "shop_id", "bill_date"),
    )
    supplier_id: Mapped[str] = mapped_column(ForeignKey("suppliers.id", ondelete="RESTRICT"), index=True)
    bill_number: Mapped[str] = mapped_column(String(60))
    bill_date: Mapped[date] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Money)
    amount_paid: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    payment_status: Mapped[PurchasePaymentStatus] = mapped_column(pg_enum(PurchasePaymentStatus))
    status: Mapped[PurchaseStatus] = mapped_column(pg_enum(PurchaseStatus), default=PurchaseStatus.ACTIVE)
    notes: Mapped[str | None] = mapped_column(String(500))

    items: Mapped[list["PurchaseItem"]] = relationship(cascade="all, delete-orphan")
    payments: Mapped[list["PurchasePayment"]] = relationship(
        cascade="all, delete-orphan", order_by="PurchasePayment.paid_at"
    )


class PurchaseItem(Base, TenantModel):
    __tablename__ = "purchase_items"
    purchase_id: Mapped[str] = mapped_column(ForeignKey("purchases.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="RESTRICT"), index=True)
    variant_id: Mapped[str | None] = mapped_column(ForeignKey("product_variants.id", ondelete="RESTRICT"))
    batch_id: Mapped[str | None] = mapped_column(ForeignKey("product_batches.id", ondelete="RESTRICT"))
    quantity: Mapped[Decimal] = mapped_column(Qty)
    purchase_price: Mapped[Decimal] = mapped_column(Money)
    mrp: Mapped[Decimal | None] = mapped_column(Money)
    batch_number: Mapped[str | None] = mapped_column(String(80))
    mfg_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    total: Mapped[Decimal] = mapped_column(Money)


class PurchasePayment(Base, TenantModel):
    """Money paid to a supplier against a purchase; needed for the supplier ledger."""

    __tablename__ = "purchase_payments"
    purchase_id: Mapped[str] = mapped_column(ForeignKey("purchases.id", ondelete="CASCADE"), index=True)
    amount: Mapped[Decimal] = mapped_column(Money)
    mode: Mapped[PaymentMode] = mapped_column(pg_enum(PaymentMode))
    reference: Mapped[str | None] = mapped_column(String(120))
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
