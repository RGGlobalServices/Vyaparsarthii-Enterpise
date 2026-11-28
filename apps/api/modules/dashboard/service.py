from datetime import date, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import today
from core.money import money
from modules.dashboard.repository import DashboardRepository
from modules.reports.service import ReportService

TOP_PRODUCTS_LIMIT = 5
LOW_STOCK_LIMIT = 20


class DashboardService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.repo = DashboardRepository(db, shop_id)
        self.reports = ReportService(db, shop_id)

    async def today(self) -> dict:
        day = today()
        return await self._overview(day, day)

    async def week(self) -> dict:
        day = today()
        return await self._overview(day - timedelta(days=6), day)

    async def month(self) -> dict:
        day = today()
        return await self._overview(day.replace(day=1), day)

    async def _overview(self, start: date, end: date) -> dict:
        pl = await self.reports.profit_loss(start, end)
        cash, udhar = await self.repo.cash_and_udhar()
        return {
            "from": start, "to": end, "total_sales": pl["sales"],
            "total_purchases": money(await self.repo.purchase_total(start, end)),
            "total_expenses": pl["total_expenses"], "net_profit": pl["net_profit"],
            "cash_in_hand": cash, "pending_udhar": money(udhar),
            "top_products": await self.repo.top_products(start, end, TOP_PRODUCTS_LIMIT),
            "low_stock_alerts": await self.repo.low_stock(LOW_STOCK_LIMIT),
        }
