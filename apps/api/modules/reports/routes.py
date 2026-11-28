from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from modules.reports.schemas import GstSummaryOut, LedgerOut, ProfitLossOut, StockValuationOut
from modules.reports.service import ReportService

router = APIRouter(prefix="/reports", tags=["reports"])


def _service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> ReportService:
    return ReportService(db, current_user.shop_id)


@router.get("/profit-loss", response_model=ProfitLossOut)
async def profit_loss(
    start: date = Query(alias="from"),
    end: date = Query(alias="to"),
    service: ReportService = Depends(_service),
):
    return await service.profit_loss(start, end)


@router.get("/stock-valuation", response_model=StockValuationOut)
async def stock_valuation(p: Pagination = Depends(pagination), service: ReportService = Depends(_service)):
    return await service.stock_valuation(p.page, p.page_size)


@router.get("/customer-ledger/{customer_id}", response_model=LedgerOut)
async def customer_ledger(
    customer_id: str,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    service: ReportService = Depends(_service),
):
    return await service.customer_ledger(customer_id, start, end)


@router.get("/supplier-ledger/{supplier_id}", response_model=LedgerOut)
async def supplier_ledger(
    supplier_id: str,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    service: ReportService = Depends(_service),
):
    return await service.supplier_ledger(supplier_id, start, end)


@router.get("/gst-summary", response_model=GstSummaryOut)
async def gst_summary(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2100),
    service: ReportService = Depends(_service),
):
    return await service.gst_summary(month, year)
