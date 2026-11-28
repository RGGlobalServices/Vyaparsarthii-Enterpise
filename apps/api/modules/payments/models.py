from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.db import Base, Money, TenantModel, pg_enum
from modules.billing.models import PaymentMode


class Payment(Base, TenantModel):
    """Money received from a customer against udhar."""

    __tablename__ = "payments"
    __table_args__ = (Index(None, "shop_id", "customer_id", "received_at"),)
    customer_id: Mapped[str] = mapped_column(ForeignKey("customers.id", ondelete="RESTRICT"))
    amount: Mapped[Decimal] = mapped_column(Money)
    mode: Mapped[PaymentMode] = mapped_column(pg_enum(PaymentMode))
    reference: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(String(500))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
