from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.billing.models import PaymentMode
from modules.payments.schemas import PaymentCreate, PaymentOut
from modules.payments.service import PaymentService
from modules.reports.schemas import LedgerOut
from modules.reports.service import ReportService

payments_router = APIRouter(prefix="/payments", tags=["payments"])
history_router = APIRouter(tags=["payments"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> PaymentService:
    return PaymentService(db, current_user.shop_id)


@payments_router.get("", response_model=Page[PaymentOut])
async def list_payments(
    customer_id: str | None = None,
    mode: PaymentMode | None = None,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    p: Pagination = Depends(pagination),
    svc: PaymentService = Depends(service),
):
    items, total = await svc.search(
        customer_id=customer_id, mode=mode, start=start, end=end, page=p.page, page_size=p.page_size
    )
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@payments_router.post("", response_model=PaymentOut, status_code=201)
async def create_payment(body: PaymentCreate, svc: PaymentService = Depends(service)):
    return await svc.create(body)


@payments_router.get("/{payment_id}", response_model=PaymentOut)
async def get_payment(payment_id: str, svc: PaymentService = Depends(service)):
    return await svc.get(payment_id)


@history_router.get("/customers/{customer_id}/udhar-history", response_model=LedgerOut)
async def udhar_history(
    customer_id: str,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    current_user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    return await ReportService(db, current_user.shop_id).customer_ledger(customer_id, start, end)


# main.py mounts only `router`
router = APIRouter()
router.include_router(payments_router)
router.include_router(history_router)
