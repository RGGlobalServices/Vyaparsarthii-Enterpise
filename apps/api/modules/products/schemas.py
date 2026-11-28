from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BeforeValidator, Field, model_validator

from core.schemas import GstRate, InModel, MoneyIn, OutModel, QtyIn, StockIn


def _blank_to_none(value):
    return None if isinstance(value, str) and not value.strip() else value


def optional_str(max_length: int):
    """Nullable text; "" means "not set" (so blank barcodes never collide)."""
    return Annotated[Annotated[str, Field(max_length=max_length)] | None, BeforeValidator(_blank_to_none)]


CategoryName = Annotated[str, Field(min_length=1, max_length=120)]
ProductName = Annotated[str, Field(min_length=1, max_length=200)]
Unit = Annotated[str, Field(min_length=1, max_length=20)]


class CategoryIn(InModel):
    name: CategoryName


class CategoryOut(OutModel):
    id: str
    name: str


class VariantCreate(InModel):
    size: optional_str(40) = None
    color: optional_str(40) = None
    sku: optional_str(80) = None
    barcode: optional_str(80) = None
    selling_price: MoneyIn | None = None  # null = use the product's price
    purchase_price: MoneyIn | None = None
    mrp: MoneyIn | None = None
    stock: StockIn = Decimal("0")

    @model_validator(mode="after")
    def _named(self):
        if not (self.size or self.color):
            raise ValueError("A variant needs a size or a colour")
        return self


class VariantUpdate(InModel):
    size: optional_str(40) = None
    color: optional_str(40) = None
    sku: optional_str(80) = None
    barcode: optional_str(80) = None
    selling_price: MoneyIn | None = None
    purchase_price: MoneyIn | None = None
    mrp: MoneyIn | None = None
    is_active: bool = None  # may be omitted, not null


class ProductCreate(InModel):
    category_id: str | None = None
    name: ProductName
    brand: optional_str(120) = None
    sku: optional_str(80) = None
    barcode: optional_str(80) = None
    unit: Unit = "pcs"
    hsn_code: optional_str(12) = None
    selling_price: MoneyIn = Decimal("0")  # GST inclusive
    purchase_price: MoneyIn = Decimal("0")
    mrp: MoneyIn | None = None
    gst_rate: GstRate = Decimal("0")
    stock: StockIn = Decimal("0")  # opening stock of a plain, non-batch product only
    min_stock: StockIn = Decimal("0")
    has_variants: bool | None = None  # null = true when variants are sent
    track_batches: bool | None = None  # null = true for medical and kirana shops
    variants: list[VariantCreate] = Field(default_factory=list, max_length=200)


class ProductUpdate(InModel):
    """No stock, variants or is_active here. Fields typed without None may be omitted but not null."""

    category_id: str | None = None
    name: ProductName = None
    brand: optional_str(120) = None
    sku: optional_str(80) = None
    barcode: optional_str(80) = None
    unit: Unit = None
    hsn_code: optional_str(12) = None
    selling_price: MoneyIn = None
    purchase_price: MoneyIn = None
    mrp: MoneyIn | None = None
    gst_rate: GstRate = None
    min_stock: StockIn = None
    has_variants: bool = None
    track_batches: bool = None


class ActiveIn(InModel):
    is_active: bool


class VariantOut(OutModel):
    id: str
    product_id: str
    size: str | None
    color: str | None
    sku: str | None
    barcode: str | None
    selling_price: Decimal | None
    purchase_price: Decimal | None
    mrp: Decimal | None
    stock: Decimal
    is_active: bool


class ProductOut(OutModel):
    id: str
    category_id: str | None
    name: str
    brand: str | None
    sku: str | None
    barcode: str | None
    unit: str
    hsn_code: str | None
    selling_price: Decimal
    purchase_price: Decimal
    mrp: Decimal | None
    gst_rate: Decimal
    stock: Decimal
    min_stock: Decimal
    has_variants: bool
    track_batches: bool
    is_active: bool
    created_at: datetime
    updated_at: datetime
    variants: list[VariantOut]


class BarcodeOut(OutModel):
    product: ProductOut
    variant: VariantOut | None  # set when the code belongs to a variant


class BatchCreate(InModel):
    variant_id: str | None = None
    batch_number: str = Field(min_length=1, max_length=80)
    mfg_date: date | None = None
    expiry_date: date | None = None
    quantity: QtyIn
    purchase_price: MoneyIn | None = None  # null = copy from the variant or product
    mrp: MoneyIn | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.mfg_date and self.expiry_date and self.expiry_date < self.mfg_date:
            raise ValueError("expiry_date cannot be before mfg_date")
        return self


class BatchOut(OutModel):
    id: str
    product_id: str
    variant_id: str | None
    batch_number: str
    mfg_date: date | None
    expiry_date: date | None
    quantity: Decimal
    purchase_price: Decimal
    mrp: Decimal | None
    created_at: datetime
