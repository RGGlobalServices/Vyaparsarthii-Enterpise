from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.salary.models import SalaryStatus
from modules.salary.schemas import SalaryGenerate, SalaryMarkPaid, SalaryOut
from modules.salary.service import SalaryService

router = APIRouter(prefix="/salary", tags=["salary"])


def _service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> SalaryService:
    return SalaryService(db, current_user.shop_id)


@router.post("/generate/{staff_id}", response_model=SalaryOut, status_code=201)
async def generate_salary(staff_id: str, data: SalaryGenerate, service: SalaryService = Depends(_service)):
    return await service.generate(staff_id, data)


@router.get("", response_model=Page[SalaryOut])
async def list_salary(
    staff_id: str | None = None,
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
    status: SalaryStatus | None = None,
    p: Pagination = Depends(pagination),
    service: SalaryService = Depends(_service),
):
    items, total = await service.search(staff_id, month, year, status, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.get("/{record_id}", response_model=SalaryOut)
async def get_salary(record_id: str, service: SalaryService = Depends(_service)):
    return await service.get(record_id)


@router.put("/{record_id}/mark-paid", response_model=SalaryOut)
async def mark_paid(record_id: str, data: SalaryMarkPaid, service: SalaryService = Depends(_service)):
    return await service.mark_paid(record_id, data.payment_mode)
