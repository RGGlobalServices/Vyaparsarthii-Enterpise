from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.cashbook.models import EntrySource, EntryType
from modules.cashbook.schemas import (
    CashBalanceOut,
    CashbookEntryOut,
    CashSummaryOut,
    ManualEntryCreate,
)
from modules.cashbook.service import CashbookService

router = APIRouter(prefix="/cashbook", tags=["cashbook"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> CashbookService:
    return CashbookService(db, current_user.shop_id)


@router.get("", response_model=Page[CashbookEntryOut])
async def list_entries(
    entry_type: EntryType | None = None,
    source: EntrySource | None = None,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    p: Pagination = Depends(pagination),
    svc: CashbookService = Depends(service),
):
    items, total = await svc.search(
        entry_type=entry_type, source=source, start=start, end=end, page=p.page, page_size=p.page_size
    )
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("/entries", response_model=CashbookEntryOut, status_code=201)
async def create_manual_entry(body: ManualEntryCreate, svc: CashbookService = Depends(service)):
    return await svc.create_manual(body)


@router.get("/balance", response_model=CashBalanceOut)
async def cash_balance(svc: CashbookService = Depends(service)):
    return await svc.balance()


@router.get("/summary", response_model=CashSummaryOut)
async def cash_summary(
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    svc: CashbookService = Depends(service),
):
    return await svc.summary(start, end)
