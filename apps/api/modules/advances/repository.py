from core.tenant import TenantRepository
from modules.advances.models import Advance, RepaymentStatus


class AdvanceRepository(TenantRepository):
    model = Advance
    label = "Advance"

    async def search(self, staff_id: str | None, status: RepaymentStatus | None, page: int, page_size: int):
        stmt = self.query()
        if staff_id:
            stmt = stmt.where(Advance.staff_id == staff_id)
        if status:
            stmt = stmt.where(Advance.repayment_status == status)
        return await self.paginate(
            stmt, page, page_size, Advance.date.desc(), Advance.created_at.desc(), Advance.id
        )
