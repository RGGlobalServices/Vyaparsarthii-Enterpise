from decimal import Decimal

from sqlalchemy import Boolean, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import ZERO, Base, Money, TenantModel


class Supplier(Base, TenantModel):
    __tablename__ = "suppliers"
    __table_args__ = (Index(None, "shop_id", "name"),)
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(15))
    email: Mapped[str | None] = mapped_column(String(160))
    gstin: Mapped[str | None] = mapped_column(String(15))
    address: Mapped[str | None] = mapped_column(String(500))
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    balance: Mapped[Decimal] = mapped_column(Money, default=ZERO)  # what the shop owes
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
