from decimal import Decimal

from sqlalchemy import func, select, update

from core.tenant import TenantRepository
from modules.bank.models import BankAccount, BankTransaction
from modules.billing.repository import check_dates


class BankRepository(TenantRepository):
    model = BankAccount
    label = "Bank account"

    async def search(self, is_active: bool, page: int, page_size: int):
        stmt = self.query().where(BankAccount.is_active == is_active)
        return await self.paginate(stmt, page, page_size, BankAccount.account_name, BankAccount.id)

    async def total_balance(self):
        stmt = select(
            func.coalesce(func.sum(BankAccount.current_balance), 0), func.count(BankAccount.id)
        ).where(BankAccount.shop_id == self.shop_id, BankAccount.is_active)
        return (await self.db.execute(stmt)).one()

    async def shift_balance(self, account_id: str, delta: Decimal) -> Decimal | None:
        """New balance, or None when the account is not active. Locks the row until commit."""
        stmt = (
            update(BankAccount)
            .where(BankAccount.id == account_id, BankAccount.shop_id == self.shop_id, BankAccount.is_active)
            .values(current_balance=BankAccount.current_balance + delta)
            .returning(BankAccount.current_balance)
            .execution_options(synchronize_session=False)
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def transactions(self, account_id, start, end, page, page_size):
        check_dates(start, end)
        stmt = self.query(BankTransaction)
        if account_id:
            stmt = stmt.where(BankTransaction.account_id == account_id)
        if start:
            stmt = stmt.where(BankTransaction.txn_date >= start)
        if end:
            stmt = stmt.where(BankTransaction.txn_date <= end)
        return await self.paginate(stmt, page, page_size, BankTransaction.seq.desc())
