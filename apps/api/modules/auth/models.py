from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from core.db import ZERO, Base, IdMixin, Money, TimestampMixin, pg_enum


class BusinessType(str, Enum):
    KIRANA = "kirana"
    MEDICAL = "medical"
    SHOES = "shoes"
    CLOTHES = "clothes"
    ELECTRIC = "electric"
    ELECTRONICS = "electronics"
    LIQUOR = "liquor"
    HARDWARE = "hardware"
    FURNITURE = "furniture"


class User(Base, IdMixin, TimestampMixin):
    __tablename__ = "users"
    phone: Mapped[str] = mapped_column(String(15), unique=True)
    name: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    token_version: Mapped[int] = mapped_column(Integer, default=0)


class Shop(Base, IdMixin, TimestampMixin):
    __tablename__ = "shops"
    owner_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    business_type: Mapped[BusinessType] = mapped_column(pg_enum(BusinessType))
    phone: Mapped[str | None] = mapped_column(String(15))
    address: Mapped[str | None] = mapped_column(String(500))
    state: Mapped[str | None] = mapped_column(String(60))
    gstin: Mapped[str | None] = mapped_column(String(15))
    # Running counters, only ever changed with atomic UPDATE ... RETURNING
    cash_balance: Mapped[Decimal] = mapped_column(Money, default=ZERO, server_default="0")
    bill_seq: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class OtpCode(Base):
    __tablename__ = "otp_codes"
    phone: Mapped[str] = mapped_column(String(15), primary_key=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
