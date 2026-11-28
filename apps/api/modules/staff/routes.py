from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.staff.models import StaffRole
from modules.staff.schemas import StaffCreate, StaffOut, StaffUpdate
from modules.staff.service import StaffService

router = APIRouter(prefix="/staff", tags=["staff"])


def _service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> StaffService:
    return StaffService(db, current_user.shop_id)


@router.get("", response_model=Page[StaffOut])
async def list_staff(
    role: StaffRole | None = None,
    is_active: bool | None = None,
    p: Pagination = Depends(pagination),
    service: StaffService = Depends(_service),
):
    items, total = await service.list(role, is_active, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.post("", response_model=StaffOut, status_code=201)
async def create_staff(data: StaffCreate, service: StaffService = Depends(_service)):
    return await service.create(data)


@router.get("/{staff_id}", response_model=StaffOut)
async def get_staff(staff_id: str, service: StaffService = Depends(_service)):
    return await service.get(staff_id)


@router.put("/{staff_id}", response_model=StaffOut)
async def update_staff(staff_id: str, data: StaffUpdate, service: StaffService = Depends(_service)):
    return await service.update(staff_id, data)


@router.delete("/{staff_id}", status_code=204)
async def delete_staff(staff_id: str, service: StaffService = Depends(_service)):
    await service.delete(staff_id)
