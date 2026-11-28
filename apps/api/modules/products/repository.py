from decimal import Decimal

from sqlalchemy import exists, func, or_, select, update
from sqlalchemy.orm import selectinload

from core.errors import NotFound
from core.tenant import TenantRepository
from modules.auth.models import Shop
from modules.billing.models import BillItem
from modules.products.models import Category, Product, ProductBatch, ProductVariant
from modules.purchases.models import PurchaseItem

WITH_VARIANTS = (selectinload(Product.variants),)
MAX_QTY = Decimal("999999999.999")  # Numeric(12, 3)


class ProductRepository(TenantRepository):
    model = Product
    label = "Product"

    async def full(self, product_id: str, *, lock: bool = False) -> Product:
        return await self.require(product_id, options=WITH_VARIANTS, lock=lock)

    async def variant(self, product_id: str, variant_id: str, *, lock: bool = False) -> ProductVariant:
        row = await self.get(variant_id, model=ProductVariant, lock=lock)
        if row is None or row.product_id != product_id:
            raise NotFound("Variant not found")
        return row

    async def business_type(self) -> str:
        return (await self.db.execute(select(Shop.business_type).where(Shop.id == self.shop_id))).scalar_one()

    async def list_categories(self, search: str | None, page: int, page_size: int):
        stmt = self.query(Category)
        if search:
            stmt = stmt.where(Category.name.icontains(search, autoescape=True))
        return await self.paginate(stmt, page, page_size, Category.name, Category.id)

    async def list_products(self, *, search, category_id, brand, low_stock, is_active, page, page_size):
        stmt = self.query().where(Product.is_active == is_active).options(*WITH_VARIANTS)
        if search:
            variant_match = exists().where(
                ProductVariant.shop_id == self.shop_id,
                ProductVariant.product_id == Product.id,
                ProductVariant.barcode.icontains(search, autoescape=True),
            )
            stmt = stmt.where(or_(
                Product.name.icontains(search, autoescape=True),
                Product.sku.icontains(search, autoescape=True),
                Product.barcode.icontains(search, autoescape=True),
                variant_match,
            ))
        if category_id:
            stmt = stmt.where(Product.category_id == category_id)
        if brand:
            stmt = stmt.where(func.lower(Product.brand) == brand.lower())
        if low_stock is not None:
            low = Product.stock <= Product.min_stock
            stmt = stmt.where(low if low_stock else ~low)
        return await self.paginate(stmt, page, page_size, Product.name, Product.id)

    async def lock_barcodes(self) -> None:
        """No DB constraint spans both tables, so barcode writes of one shop are serialised."""
        await self.db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"barcode:{self.shop_id}"))))

    async def barcode_taken(self, codes: list[str], *, exclude_id: str | None = None) -> str | None:
        for model in (Product, ProductVariant):
            stmt = self.query(model).with_only_columns(model.barcode).where(model.barcode.in_(codes))
            if exclude_id:
                stmt = stmt.where(model.id != exclude_id)
            found = (await self.db.execute(stmt.limit(1))).scalar_one_or_none()
            if found is not None:
                return found
        return None

    async def find_by_barcode(self, code: str) -> tuple[Product, ProductVariant | None] | None:
        stmt = self.query().where(Product.barcode == code, Product.is_active).options(*WITH_VARIANTS)
        product = (await self.db.execute(stmt)).scalar_one_or_none()
        if product is not None:
            return product, None
        stmt = (
            self.query(ProductVariant)
            .join(Product, (Product.id == ProductVariant.product_id) & (Product.shop_id == self.shop_id))
            .where(ProductVariant.barcode == code, ProductVariant.is_active, Product.is_active)
        )
        variant = (await self.db.execute(stmt)).scalar_one_or_none()
        if variant is None:
            return None
        return await self.full(variant.product_id), variant

    async def has_stock_records(self, product_id: str) -> bool:
        """Batches or bill/purchase lines: stock existed, and cancelling those lines would move it again."""
        for model in (ProductBatch, BillItem, PurchaseItem):
            stmt = self.query(model).with_only_columns(model.id).where(model.product_id == product_id).limit(1)
            if (await self.db.execute(stmt)).first() is not None:
                return True
        return False

    async def add_stock(self, model, row_id: str, quantity: Decimal) -> bool:
        stmt = (
            update(model)
            .where(model.id == row_id, model.shop_id == self.shop_id, model.stock <= MAX_QTY - quantity)
            .values(stock=model.stock + quantity)
            .returning(model.stock)
            .execution_options(synchronize_session=False)
        )
        return (await self.db.execute(stmt)).first() is not None

    async def list_batches(self, product_id: str, page: int, page_size: int):
        stmt = self.query(ProductBatch).where(ProductBatch.product_id == product_id)
        return await self.paginate(
            stmt, page, page_size,
            ProductBatch.expiry_date.asc().nulls_first(), ProductBatch.created_at, ProductBatch.id,
        )
