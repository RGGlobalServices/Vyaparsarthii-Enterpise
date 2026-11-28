from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.suppliers.schemas import SupplierCreate, SupplierOut, SupplierUpdate
from modules.suppliers.service import SupplierService

router = APIRouter(prefix="/suppliers", tags=["suppliers"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> SupplierService:
    return SupplierService(db, current_user.shop_id)


@router.get("", response_model=Page[SupplierOut])
async def list_suppliers(
    search: str | None = None,
    is_active: bool = True,
    p: Pagination = Depends(pagination),
    svc: SupplierService = Depends(service),
):
    items, total = await svc.search(search, is_active, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("", response_model=SupplierOut, status_code=201)
async def create_supplier(body: SupplierCreate, svc: SupplierService = Depends(service)):
    return await svc.create(body)


@router.get("/{supplier_id}", response_model=SupplierOut)
async def get_supplier(supplier_id: str, svc: SupplierService = Depends(service)):
    return await svc.get(supplier_id)


@router.put("/{supplier_id}", response_model=SupplierOut)
@router.patch("/{supplier_id}", response_model=SupplierOut)
async def update_supplier(supplier_id: str, body: SupplierUpdate, svc: SupplierService = Depends(service)):
    return await svc.update(supplier_id, body)


@router.delete("/{supplier_id}", status_code=204)
async def delete_supplier(supplier_id: str, svc: SupplierService = Depends(service)):
    await svc.delete(supplier_id)
