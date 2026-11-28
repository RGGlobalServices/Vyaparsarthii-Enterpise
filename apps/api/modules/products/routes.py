from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.products.schemas import (
    ActiveIn, BarcodeOut, BatchCreate, BatchOut, CategoryIn, CategoryOut, ProductCreate, ProductOut,
    ProductUpdate, VariantCreate, VariantOut, VariantUpdate,
)
from modules.products.service import ProductService

router = APIRouter(tags=["products"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> ProductService:
    return ProductService(db, current_user.shop_id)


def _page(result: tuple[list, int], p: Pagination) -> dict:
    return {"items": result[0], "total": result[1], "page": p.page, "page_size": p.page_size}


@router.get("/categories", response_model=Page[CategoryOut])
async def list_categories(
    search: str | None = None, p: Pagination = Depends(pagination), svc: ProductService = Depends(service)
):
    return _page(await svc.list_categories(search, p.page, p.page_size), p)


@router.post("/categories", response_model=CategoryOut, status_code=201)
async def create_category(body: CategoryIn, svc: ProductService = Depends(service)):
    return await svc.create_category(body.name)


@router.get("/categories/{category_id}", response_model=CategoryOut)
async def get_category(category_id: str, svc: ProductService = Depends(service)):
    return await svc.get_category(category_id)


@router.put("/categories/{category_id}", response_model=CategoryOut)
@router.patch("/categories/{category_id}", response_model=CategoryOut)
async def update_category(category_id: str, body: CategoryIn, svc: ProductService = Depends(service)):
    return await svc.update_category(category_id, body.name)


@router.delete("/categories/{category_id}", status_code=204)
async def delete_category(category_id: str, svc: ProductService = Depends(service)):
    await svc.delete_category(category_id)


@router.get("/products", response_model=Page[ProductOut])
async def list_products(
    search: str | None = None,
    category_id: str | None = None,
    brand: str | None = None,
    low_stock: bool | None = None,
    is_active: bool = True,
    p: Pagination = Depends(pagination),
    svc: ProductService = Depends(service),
):
    return _page(await svc.list_products(
        search=search, category_id=category_id, brand=brand, low_stock=low_stock, is_active=is_active,
        page=p.page, page_size=p.page_size,
    ), p)


@router.post("/products", response_model=ProductOut, status_code=201)
async def create_product(body: ProductCreate, svc: ProductService = Depends(service)):
    return await svc.create(body)


@router.get("/products/barcode/{code:path}", response_model=BarcodeOut)
async def lookup_barcode(code: str, svc: ProductService = Depends(service)):
    return await svc.by_barcode(code)


@router.get("/products/{product_id}", response_model=ProductOut)
async def get_product(product_id: str, svc: ProductService = Depends(service)):
    return await svc.get(product_id)


@router.put("/products/{product_id}", response_model=ProductOut)
@router.patch("/products/{product_id}", response_model=ProductOut)
async def update_product(product_id: str, body: ProductUpdate, svc: ProductService = Depends(service)):
    return await svc.update(product_id, body)


@router.patch("/products/{product_id}/active", response_model=ProductOut)
async def set_product_active(product_id: str, body: ActiveIn, svc: ProductService = Depends(service)):
    return await svc.set_active(product_id, body.is_active)


@router.delete("/products/{product_id}", status_code=204)
async def delete_product(product_id: str, svc: ProductService = Depends(service)):
    await svc.set_active(product_id, False)


@router.post("/products/{product_id}/variants", response_model=VariantOut, status_code=201)
async def add_variant(product_id: str, body: VariantCreate, svc: ProductService = Depends(service)):
    return await svc.add_variant(product_id, body)


@router.patch("/products/{product_id}/variants/{variant_id}", response_model=VariantOut)
async def update_variant(
    product_id: str, variant_id: str, body: VariantUpdate, svc: ProductService = Depends(service)
):
    return await svc.update_variant(product_id, variant_id, body)


@router.get("/products/{product_id}/batches", response_model=Page[BatchOut])
async def list_batches(
    product_id: str, p: Pagination = Depends(pagination), svc: ProductService = Depends(service)
):
    return _page(await svc.list_batches(product_id, p.page, p.page_size), p)


@router.post("/products/{product_id}/batches", response_model=BatchOut, status_code=201)
async def add_batch(product_id: str, body: BatchCreate, svc: ProductService = Depends(service)):
    return await svc.add_batch(product_id, body)
