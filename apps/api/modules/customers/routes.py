from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.customers.schemas import CustomerCreate, CustomerOut, CustomerUpdate, TransactionsOut
from modules.customers.service import CustomerService

router = APIRouter(prefix="/customers", tags=["customers"])


def service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> CustomerService:
    return CustomerService(db, current_user.shop_id)


@router.get("", response_model=Page[CustomerOut])
async def list_customers(
    search: str | None = None,
    is_active: bool = True,
    p: Pagination = Depends(pagination),
    svc: CustomerService = Depends(service),
):
    items, total = await svc.search(search, is_active, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("", response_model=CustomerOut, status_code=201)
async def create_customer(body: CustomerCreate, svc: CustomerService = Depends(service)):
    return await svc.create(body)


@router.get("/{customer_id}", response_model=CustomerOut)
async def get_customer(customer_id: str, svc: CustomerService = Depends(service)):
    return await svc.get(customer_id)


@router.put("/{customer_id}", response_model=CustomerOut)
@router.patch("/{customer_id}", response_model=CustomerOut)
async def update_customer(customer_id: str, body: CustomerUpdate, svc: CustomerService = Depends(service)):
    return await svc.update(customer_id, body)


@router.delete("/{customer_id}", status_code=204)
async def delete_customer(customer_id: str, svc: CustomerService = Depends(service)):
    await svc.delete(customer_id)


@router.get("/{customer_id}/transactions", response_model=TransactionsOut)
async def customer_transactions(
    customer_id: str, p: Pagination = Depends(pagination), svc: CustomerService = Depends(service)
):
    return await svc.transactions(customer_id, p.page, p.page_size)
