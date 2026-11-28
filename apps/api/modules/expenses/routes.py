from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.expenses.models import ExpenseCategory, ExpensePaymentMode
from modules.expenses.schemas import ExpenseCreate, ExpenseOut, ExpenseUpdate, MonthSummaryOut
from modules.expenses.service import ExpenseService

router = APIRouter(prefix="/expenses", tags=["expenses"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> ExpenseService:
    return ExpenseService(db, current_user.shop_id)


@router.get("", response_model=Page[ExpenseOut])
async def list_expenses(
    category: ExpenseCategory | None = None,
    payment_mode: ExpensePaymentMode | None = None,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    p: Pagination = Depends(pagination),
    svc: ExpenseService = Depends(service),
):
    items, total = await svc.search(
        category=category, payment_mode=payment_mode, start=start, end=end,
        page=p.page, page_size=p.page_size,
    )
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("", response_model=ExpenseOut, status_code=201)
async def create_expense(body: ExpenseCreate, svc: ExpenseService = Depends(service)):
    return await svc.create(body)


@router.get("/summary/month", response_model=MonthSummaryOut)
async def month_summary(
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=1900, le=9000),
    svc: ExpenseService = Depends(service),
):
    return await svc.month_summary(month, year)


@router.get("/{expense_id}", response_model=ExpenseOut)
async def get_expense(expense_id: str, svc: ExpenseService = Depends(service)):
    return await svc.get(expense_id)


@router.put("/{expense_id}", response_model=ExpenseOut)
@router.patch("/{expense_id}", response_model=ExpenseOut)
async def update_expense(expense_id: str, body: ExpenseUpdate, svc: ExpenseService = Depends(service)):
    return await svc.update(expense_id, body)


@router.delete("/{expense_id}", status_code=204)
async def delete_expense(expense_id: str, svc: ExpenseService = Depends(service)):
    await svc.delete(expense_id)
