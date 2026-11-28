from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from core.errors import AppError, Conflict, NotFound
from modules.auth.models import BusinessType
from modules.products.models import Category, Product, ProductBatch, ProductVariant
from modules.products.repository import MAX_QTY, ProductRepository
from modules.products.schemas import BatchCreate, ProductCreate, ProductUpdate, VariantCreate, VariantUpdate

# Lock order for every write here: shop barcode lock -> product row -> variant row.


class ProductService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.repo = ProductRepository(db, shop_id)

    # categories

    async def list_categories(self, search, page, page_size):
        return await self.repo.list_categories(search, page, page_size)

    async def get_category(self, category_id: str) -> Category:
        return await self.repo.require(category_id, model=Category)

    async def create_category(self, name: str) -> Category:
        category = self.repo.add(Category(name=name))
        await self.db.commit()
        return category

    async def update_category(self, category_id: str, name: str) -> Category:
        category = await self.get_category(category_id)
        category.name = name
        await self.db.commit()
        return category

    async def delete_category(self, category_id: str) -> None:
        # Categories have no active flag; the FK un-categorises the products.
        await self.db.delete(await self.get_category(category_id))
        await self.db.commit()

    # products

    async def list_products(self, **filters):
        return await self.repo.list_products(**filters)

    async def get(self, product_id: str) -> Product:
        return await self.repo.full(product_id)

    async def by_barcode(self, code: str) -> dict:
        found = await self.repo.find_by_barcode(code)
        if found is None:
            raise NotFound("No product with this barcode")
        return {"product": found[0], "variant": found[1]}

    async def _check_barcodes(self, codes: list[str | None], exclude_id: str | None = None) -> None:
        """Caller must hold lock_barcodes()."""
        codes = [c for c in codes if c]
        if len(codes) != len(set(codes)):
            raise Conflict("The same barcode is used more than once")
        if codes:
            taken = await self.repo.barcode_taken(codes, exclude_id=exclude_id)
            if taken is not None:
                raise Conflict(f"Barcode {taken} is already used by another product or variant (active or inactive)")

    async def create(self, body: ProductCreate) -> Product:
        data = body.model_dump(exclude={"variants"})
        if body.category_id is not None:
            await self.get_category(body.category_id)
        has_variants = bool(body.variants) if body.has_variants is None else body.has_variants
        if body.variants and not has_variants:
            raise AppError("has_variants cannot be false when variants are given")
        track = body.track_batches
        if track is None:
            track = await self.repo.business_type() in (BusinessType.MEDICAL, BusinessType.KIRANA)
        if has_variants and body.stock:
            raise AppError("Set opening stock on each variant, not on the product")
        if track and (body.stock or any(v.stock for v in body.variants)):
            raise AppError(
                "Batch-tracked products start with 0 stock; add it as batches (or send track_batches=false)"
            )
        stock = sum((v.stock for v in body.variants), Decimal("0")) if has_variants else body.stock
        if stock > MAX_QTY:
            raise AppError("Total stock is too large")
        await self.repo.lock_barcodes()
        await self._check_barcodes([body.barcode, *(v.barcode for v in body.variants)])
        data.update(has_variants=has_variants, track_batches=track, stock=stock)
        product = self.repo.add(Product(**data))
        product.variants = [ProductVariant(shop_id=self.repo.shop_id, **v.model_dump()) for v in body.variants]
        await self.db.flush()
        product = await self.repo.full(product.id)
        await self.db.commit()
        return product

    async def update(self, product_id: str, body: ProductUpdate) -> Product:
        data = body.model_dump(exclude_unset=True)
        if "barcode" in data:
            await self.repo.lock_barcodes()
        product = await self.repo.full(product_id, lock=True)
        if data.get("category_id") is not None:
            await self.get_category(data["category_id"])
        if data.get("barcode"):
            await self._check_barcodes([data["barcode"]], exclude_id=product.id)
        changed = [f for f in ("has_variants", "track_batches") if f in data and data[f] != getattr(product, f)]
        if changed:
            if product.stock or await self.repo.has_stock_records(product.id):
                raise Conflict(f"{' and '.join(changed)} cannot be changed once the product has had stock")
            if "has_variants" in changed and product.variants:
                raise Conflict("has_variants cannot be turned off while the product has variants")
        for field, value in data.items():
            setattr(product, field, value)
        await self.db.flush()
        product = await self.repo.full(product_id)
        await self.db.commit()
        return product

    async def set_active(self, product_id: str, is_active: bool) -> Product:
        product = await self.repo.full(product_id, lock=True)
        product.is_active = is_active
        await self.db.flush()
        product = await self.repo.full(product_id)
        await self.db.commit()
        return product

    # variants

    async def add_variant(self, product_id: str, body: VariantCreate) -> ProductVariant:
        await self.repo.lock_barcodes()
        product = await self.repo.full(product_id, lock=True)
        if not product.has_variants:
            if product.stock or await self.repo.has_stock_records(product.id):
                raise Conflict("Cannot add variants to a product that already has stock history")
            product.has_variants = True
        if product.track_batches and body.stock:
            raise AppError("Batch-tracked variants start with 0 stock; add it as batches")
        await self._check_barcodes([body.barcode])
        variant = self.repo.add(ProductVariant(product_id=product.id, **body.model_dump()))
        await self.db.flush()
        if body.stock and not await self.repo.add_stock(Product, product.id, body.stock):
            raise AppError("Total stock is too large")
        variant = await self.repo.variant(product_id, variant.id)
        await self.db.commit()
        return variant

    async def update_variant(self, product_id: str, variant_id: str, body: VariantUpdate) -> ProductVariant:
        data = body.model_dump(exclude_unset=True)
        if "barcode" in data:
            await self.repo.lock_barcodes()
        await self.repo.require(product_id, lock=True)
        variant = await self.repo.variant(product_id, variant_id, lock=True)
        if data.get("barcode"):
            await self._check_barcodes([data["barcode"]], exclude_id=variant.id)
        if data.get("is_active") is False and variant.stock:
            # Product.stock counts sellable units, so stocked variants cannot be hidden.
            raise Conflict("A variant with stock cannot be deactivated")
        for field, value in data.items():
            setattr(variant, field, value)
        if not (variant.size or variant.color):
            raise AppError("A variant needs a size or a colour")
        await self.db.flush()
        variant = await self.repo.variant(product_id, variant_id)
        await self.db.commit()
        return variant

    # batches

    async def list_batches(self, product_id: str, page: int, page_size: int):
        await self.repo.require(product_id)
        return await self.repo.list_batches(product_id, page, page_size)

    async def add_batch(self, product_id: str, body: BatchCreate) -> ProductBatch:
        product = await self.repo.require(product_id, lock=True)
        variant = None
        if body.variant_id is not None:
            variant = await self.repo.variant(product.id, body.variant_id, lock=True)
        if not product.track_batches:
            raise AppError("This product does not track batches")
        if product.has_variants and variant is None:
            raise AppError("variant_id is required for a product with variants")
        if not product.is_active or (variant is not None and not variant.is_active):
            raise Conflict("Cannot add stock to an inactive product or variant")
        data = body.model_dump()
        if body.purchase_price is None:
            own = variant.purchase_price if variant is not None else None
            data["purchase_price"] = product.purchase_price if own is None else own
        batch = self.repo.add(ProductBatch(product_id=product.id, **data))
        await self.db.flush()
        added = await self.repo.add_stock(Product, product.id, body.quantity)
        if added and variant is not None:
            added = await self.repo.add_stock(ProductVariant, variant.id, body.quantity)
        if not added:
            raise AppError("Total stock is too large")
        batch = await self.repo.require(batch.id, model=ProductBatch)  # DB-rounded decimals
        await self.db.commit()
        return batch
