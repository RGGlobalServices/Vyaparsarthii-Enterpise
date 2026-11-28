import uuid
from collections.abc import AsyncIterator
from datetime import datetime
from decimal import Decimal
from enum import Enum

from sqlalchemy import DateTime, ForeignKey, MetaData, Numeric, String, func
from sqlalchemy import Enum as SAEnum
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from core.config import get_settings


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    # eager_defaults avoids implicit (illegal in async) lazy reloads of server defaults
    __mapper_args__ = {"eager_defaults": True}


Money = Numeric(12, 2)
Qty = Numeric(12, 3)  # kirana/hardware sell by weight and length
ZERO = Decimal("0.00")


def new_id() -> str:
    return str(uuid.uuid4())


def pg_enum(cls: type[Enum]) -> SAEnum:
    """Native PG enum that stores the enum *values* (lowercase)."""
    return SAEnum(cls, name=cls.__name__.lower(), values_callable=lambda e: [m.value for m in e])


class IdMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ShopColumn:
    shop_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shops.id", ondelete="CASCADE"), index=True
    )


class TenantModel(IdMixin, ShopColumn, TimestampMixin):
    """Columns shared by every shop-owned table."""


engine = create_async_engine(get_settings().DATABASE_URL, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Services commit once per request; anything uncommitted is rolled back on close."""
    async with SessionLocal() as session:
        yield session
