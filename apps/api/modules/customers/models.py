from decimal import Decimal

from sqlalchemy import Boolean, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import ZERO, Base, Money, TenantModel


class Customer(Base, TenantModel):
    __tablename__ = "customers"
    __table_args__ = (Index(None, "shop_id", "name"), Index(None, "shop_id", "phone"))
    name: Mapped[str] = mapped_column(String(160))
    phone: Mapped[str | None] = mapped_column(String(15))
    email: Mapped[str | None] = mapped_column(String(160))
    gstin: Mapped[str | None] = mapped_column(String(15))
    address: Mapped[str | None] = mapped_column(String(500))
    opening_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    # What the customer owes. Negative = shop holds credit for them (e.g. paid bill later cancelled).
    udhar_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
