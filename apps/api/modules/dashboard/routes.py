from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from core.db import get_db
from core.dependencies import CurrentUser, get_current_user
from modules.dashboard.schemas import DashboardOut
from modules.dashboard.service import DashboardService

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def _service(
    current_user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)
) -> DashboardService:
    return DashboardService(db, current_user.shop_id)


@router.get("/today", response_model=DashboardOut)
async def dashboard_today(service: DashboardService = Depends(_service)):
    return await service.today()


@router.get("/week", response_model=DashboardOut)
async def dashboard_week(service: DashboardService = Depends(_service)):
    return await service.week()


@router.get("/month", response_model=DashboardOut)
async def dashboard_month(service: DashboardService = Depends(_service)):
    return await service.month()
