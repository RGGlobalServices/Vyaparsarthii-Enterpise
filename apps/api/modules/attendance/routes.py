from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, Pagination, get_current_user, pagination
from core.schemas import Page
from modules.attendance.schemas import AttendanceMonth, AttendanceOut, AttendanceUpdate, AttendanceUpsert
from modules.attendance.service import AttendanceService

router = APIRouter(prefix="/attendance", tags=["attendance"])


def _service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> AttendanceService:
    return AttendanceService(db, current_user.shop_id)


@router.post("", response_model=AttendanceOut, status_code=201)
async def mark_attendance(data: AttendanceUpsert, service: AttendanceService = Depends(_service)):
    return await service.mark(data)


@router.get("", response_model=Page[AttendanceOut])
async def list_attendance(
    staff_id: str | None = None,
    month: int | None = Query(None, ge=1, le=12),
    year: int | None = Query(None, ge=2000, le=2100),
    p: Pagination = Depends(pagination),
    service: AttendanceService = Depends(_service),
):
    items, total = await service.search(staff_id, month, year, p.page, p.page_size)
    return {"items": items, "total": total, "page": p.page, "page_size": p.page_size}


@router.get("/staff/{staff_id}/month", response_model=AttendanceMonth)
async def staff_month(
    staff_id: str,
    month: int = Query(ge=1, le=12),
    year: int = Query(ge=2000, le=2100),
    service: AttendanceService = Depends(_service),
):
    return await service.month_summary(staff_id, month, year)


@router.put("/{attendance_id}", response_model=AttendanceOut)
async def update_attendance(
    attendance_id: str, data: AttendanceUpdate, service: AttendanceService = Depends(_service)
):
    return await service.update(attendance_id, data)
