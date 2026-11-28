from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.purchases.models import PurchasePaymentStatus, PurchaseStatus
from modules.purchases.schemas import (
    PurchaseCreate,
    PurchaseOut,
    PurchasePaymentCreate,
    PurchaseSummaryOut,
    PurchaseUpdate,
)
from modules.purchases.service import PurchaseService

router = APIRouter(prefix="/purchases", tags=["purchases"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> PurchaseService:
    return PurchaseService(db, current_user.shop_id)


@router.get("", response_model=Page[PurchaseSummaryOut])
async def list_purchases(
    search: str | None = None,
    supplier_id: str | None = None,
    status: PurchaseStatus | None = None,
    payment_status: PurchasePaymentStatus | None = None,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    p: Pagination = Depends(pagination),
    svc: PurchaseService = Depends(service),
):
    items, total = await svc.search(
        search=search, supplier_id=supplier_id, status=status, payment_status=payment_status,
        start=start, end=end, page=p.page, page_size=p.page_size,
    )
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("", response_model=PurchaseOut, status_code=201)
async def create_purchase(body: PurchaseCreate, svc: PurchaseService = Depends(service)):
    return await svc.create(body)


@router.get("/{purchase_id}", response_model=PurchaseOut)
async def get_purchase(purchase_id: str, svc: PurchaseService = Depends(service)):
    return await svc.get(purchase_id)


@router.put("/{purchase_id}", response_model=PurchaseOut)
async def update_purchase(
    purchase_id: str, body: PurchaseUpdate, svc: PurchaseService = Depends(service)
):
    return await svc.update(purchase_id, body)


@router.delete("/{purchase_id}", status_code=204)
async def delete_purchase(purchase_id: str, svc: PurchaseService = Depends(service)):
    """Soft delete: the same as cancelling."""
    await svc.cancel(purchase_id)


@router.post("/{purchase_id}/record-payment", response_model=PurchaseOut, status_code=201)
async def pay_purchase(
    purchase_id: str, body: PurchasePaymentCreate, svc: PurchaseService = Depends(service)
):
    return await svc.add_payment(purchase_id, body)


@router.post("/{purchase_id}/cancel", response_model=PurchaseOut)
async def cancel_purchase(purchase_id: str, svc: PurchaseService = Depends(service)):
    return await svc.cancel(purchase_id)
