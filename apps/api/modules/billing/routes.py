from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.billing.models import BillStatus, PaymentMode
from modules.billing.schemas import BillCreate, BillOut, BillSummaryOut, TodaySummaryOut
from modules.billing.service import BillingService

router = APIRouter(prefix="/bills", tags=["billing"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> BillingService:
    return BillingService(db, current_user.shop_id, current_user.user_id)


@router.get("", response_model=Page[BillSummaryOut])
async def list_bills(
    search: str | None = None,
    customer_id: str | None = None,
    status: BillStatus | None = None,
    payment_mode: PaymentMode | None = None,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    p: Pagination = Depends(pagination),
    svc: BillingService = Depends(service),
):
    items, total = await svc.search(
        search=search, customer_id=customer_id, status=status, payment_mode=payment_mode,
        start=start, end=end, page=p.page, page_size=p.page_size,
    )
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("", response_model=BillOut, status_code=201)
async def create_bill(body: BillCreate, svc: BillingService = Depends(service)):
    return await svc.create(body)


@router.get("/today-summary", response_model=TodaySummaryOut)
async def today_summary(svc: BillingService = Depends(service)):
    return await svc.today_summary()


@router.get("/{bill_id}", response_model=BillOut)
async def get_bill(bill_id: str, svc: BillingService = Depends(service)):
    return await svc.get(bill_id)


@router.post("/{bill_id}/cancel", response_model=BillOut)
async def cancel_bill(bill_id: str, svc: BillingService = Depends(service)):
    return await svc.cancel(bill_id)
