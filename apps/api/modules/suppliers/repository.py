from sqlalchemy import or_

from core.tenant import TenantRepository
from modules.suppliers.models import Supplier


class SupplierRepository(TenantRepository):
    model = Supplier
    label = "Supplier"

    async def search(self, search: str | None, is_active: bool, page: int, page_size: int):
        stmt = self.query().where(Supplier.is_active == is_active)
        if search:
            stmt = stmt.where(or_(
                Supplier.name.icontains(search, autoescape=True),
                Supplier.phone.icontains(search, autoescape=True),
            ))
        return await self.paginate(stmt, page, page_size, Supplier.name, Supplier.id)
