from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.bank.schemas import (
    AccountCreate,
    AccountOut,
    AccountUpdate,
    BankBalanceOut,
    BankTxnCreate,
    BankTxnOut,
)
from modules.bank.service import BankService

router = APIRouter(prefix="/bank", tags=["bank"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> BankService:
    return BankService(db, current_user.shop_id)


@router.get("/balance", response_model=BankBalanceOut)
async def total_balance(svc: BankService = Depends(service)):
    return await svc.total_balance()


@router.get("/accounts", response_model=Page[AccountOut])
async def list_accounts(
    is_active: bool = True, p: Pagination = Depends(pagination), svc: BankService = Depends(service)
):
    items, total = await svc.search(is_active, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("/accounts", response_model=AccountOut, status_code=201)
async def create_account(body: AccountCreate, svc: BankService = Depends(service)):
    return await svc.create(body)


@router.get("/accounts/{account_id}", response_model=AccountOut)
async def get_account(account_id: str, svc: BankService = Depends(service)):
    return await svc.get(account_id)


@router.put("/accounts/{account_id}", response_model=AccountOut)
@router.patch("/accounts/{account_id}", response_model=AccountOut)
async def update_account(account_id: str, body: AccountUpdate, svc: BankService = Depends(service)):
    return await svc.update(account_id, body)


@router.delete("/accounts/{account_id}", status_code=204)
async def delete_account(account_id: str, svc: BankService = Depends(service)):
    await svc.delete(account_id)


@router.get("/transactions", response_model=Page[BankTxnOut])
async def list_transactions(
    account_id: str | None = None,
    start: date | None = Query(None, alias="from"),
    end: date | None = Query(None, alias="to"),
    p: Pagination = Depends(pagination),
    svc: BankService = Depends(service),
):
    items, total = await svc.transactions(account_id, start, end, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("/transactions", response_model=BankTxnOut, status_code=201)
async def create_transaction(body: BankTxnCreate, svc: BankService = Depends(service)):
    return await svc.add_transaction(body)
