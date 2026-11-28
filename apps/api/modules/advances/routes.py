from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.advances.models import RepaymentStatus
from modules.advances.schemas import AdvanceCreate, AdvanceOut, AdvanceUpdate
from modules.advances.service import AdvanceService

# No prefix: this router also serves /staff/{staff_id}/advances.
router = APIRouter(tags=["advances"])


def _service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> AdvanceService:
    return AdvanceService(db, current_user.shop_id)


@router.get("/advances", response_model=Page[AdvanceOut])
async def list_advances(
    staff_id: str | None = None,
    repayment_status: RepaymentStatus | None = None,
    p: Pagination = Depends(pagination),
    service: AdvanceService = Depends(_service),
):
    items, total = await service.search(staff_id, repayment_status, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("/advances", response_model=AdvanceOut, status_code=201)
async def create_advance(data: AdvanceCreate, service: AdvanceService = Depends(_service)):
    return await service.create(data)


@router.get("/advances/{advance_id}", response_model=AdvanceOut)
async def get_advance(advance_id: str, service: AdvanceService = Depends(_service)):
    return await service.get(advance_id)


@router.put("/advances/{advance_id}", response_model=AdvanceOut)
async def update_advance(advance_id: str, data: AdvanceUpdate, service: AdvanceService = Depends(_service)):
    return await service.update(advance_id, data)


@router.delete("/advances/{advance_id}", status_code=204)
async def delete_advance(advance_id: str, service: AdvanceService = Depends(_service)):
    await service.delete(advance_id)


@router.get("/staff/{staff_id}/advances", response_model=Page[AdvanceOut])
async def staff_advances(
    staff_id: str,
    repayment_status: RepaymentStatus | None = None,
    p: Pagination = Depends(pagination),
    service: AdvanceService = Depends(_service),
):
    items, total = await service.search(staff_id, repayment_status, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}
