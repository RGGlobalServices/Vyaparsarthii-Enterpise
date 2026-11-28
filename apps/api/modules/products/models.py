from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, Date, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from core.db import ZERO, Base, Money, Qty, TenantModel


class Category(Base, TenantModel):
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("shop_id", "name"),)
    name: Mapped[str] = mapped_column(String(120))


class Product(Base, TenantModel):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("shop_id", "barcode"),
        Index(None, "shop_id", "name"),
        CheckConstraint("stock >= 0", name="stock_non_negative"),
    )
    category_id: Mapped[str | None] = mapped_column(ForeignKey("categories.id", ondelete="SET NULL"))
    name: Mapped[str] = mapped_column(String(200))
    brand: Mapped[str | None] = mapped_column(String(120))
    sku: Mapped[str | None] = mapped_column(String(80))
    barcode: Mapped[str | None] = mapped_column(String(80))
    unit: Mapped[str] = mapped_column(String(20), default="pcs")
    hsn_code: Mapped[str | None] = mapped_column(String(12))
    selling_price: Mapped[Decimal] = mapped_column(Money, default=ZERO)  # GST inclusive
    purchase_price: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    mrp: Mapped[Decimal | None] = mapped_column(Money)
    gst_rate: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=ZERO)
    # Total sellable units. For variant/batch products this is the sum of the children.
    stock: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    min_stock: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    has_variants: Mapped[bool] = mapped_column(Boolean, default=False)
    track_batches: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    variants: Mapped[list["ProductVariant"]] = relationship(
        back_populates="product", cascade="all, delete-orphan", order_by="ProductVariant.created_at"
    )


class ProductVariant(Base, TenantModel):
    __tablename__ = "product_variants"
    __table_args__ = (
        UniqueConstraint("shop_id", "barcode"),
        CheckConstraint("stock >= 0", name="stock_non_negative"),
    )
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), index=True)
    size: Mapped[str | None] = mapped_column(String(40))
    color: Mapped[str | None] = mapped_column(String(40))
    sku: Mapped[str | None] = mapped_column(String(80))
    barcode: Mapped[str | None] = mapped_column(String(80))
    selling_price: Mapped[Decimal | None] = mapped_column(Money)  # None = use product price
    purchase_price: Mapped[Decimal | None] = mapped_column(Money)
    mrp: Mapped[Decimal | None] = mapped_column(Money)
    stock: Mapped[Decimal] = mapped_column(Qty, default=Decimal("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    product: Mapped[Product] = relationship(back_populates="variants")


class ProductBatch(Base, TenantModel):
    __tablename__ = "product_batches"
    __table_args__ = (
        Index(None, "shop_id", "product_id", "expiry_date"),
        CheckConstraint("quantity >= 0", name="quantity_non_negative"),
    )
    product_id: Mapped[str] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    variant_id: Mapped[str | None] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    batch_number: Mapped[str] = mapped_column(String(80))
    mfg_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    quantity: Mapped[Decimal] = mapped_column(Qty)
    purchase_price: Mapped[Decimal] = mapped_column(Money, default=ZERO)
    mrp: Mapped[Decimal | None] = mapped_column(Money)
