from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import today
from core.errors import AppError, Conflict
from core.money import money
from modules.bank.models import BankAccount, BankTransaction, BankTxnType
from modules.bank.repository import BankRepository
from modules.bank.schemas import AccountCreate, AccountUpdate, BankTxnCreate


class BankService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.db = db
        self.repo = BankRepository(db, shop_id)

    async def search(self, is_active, page, page_size):
        return await self.repo.search(is_active, page, page_size)

    async def get(self, account_id: str) -> BankAccount:
        return await self.repo.require(account_id)

    async def total_balance(self) -> dict:
        total, count = await self.repo.total_balance()
        return {"total_balance": money(total), "account_count": count}

    async def create(self, body: AccountCreate) -> BankAccount:
        account = self.repo.add(BankAccount(**body.model_dump(), current_balance=body.opening_balance))
        await self.db.flush()
        account = await self.get(account.id)  # DB-scaled decimals
        await self.db.commit()
        return account

    async def update(self, account_id: str, body: AccountUpdate) -> BankAccount:
        account = await self.repo.require(account_id, lock=True)
        for field, value in body.model_dump(exclude_unset=True).items():
            setattr(account, field, value)
        await self.db.flush()
        account = await self.get(account_id)
        await self.db.commit()
        return account

    async def delete(self, account_id: str) -> None:
        account = await self.repo.require(account_id, lock=True)
        if account.current_balance != 0:
            raise Conflict("Bring the balance to zero before closing this account")
        account.is_active = False
        await self.db.commit()

    async def transactions(self, account_id, start, end, page, page_size):
        if account_id:
            await self.get(account_id)
        return await self.repo.transactions(account_id, start, end, page, page_size)

    async def add_transaction(self, body: BankTxnCreate) -> BankTransaction:
        await self.get(body.account_id)
        day = body.txn_date or today()
        if day.year < 1900 or day > today():
            raise AppError("txn_date is out of range")
        signed = body.amount if body.txn_type == BankTxnType.CREDIT else -body.amount
        # Negative balances are allowed: overdraft accounts exist and this ledger is manual.
        balance = await self.repo.shift_balance(body.account_id, signed)
        if balance is None:
            raise Conflict("This account is closed")
        txn = self.repo.add(BankTransaction(
            **body.model_dump(exclude={"txn_date"}), txn_date=day,
            balance_after=balance,
        ))
        await self.db.flush()
        txn = await self.repo.require(txn.id, model=BankTransaction)
        await self.db.commit()
        return txn
