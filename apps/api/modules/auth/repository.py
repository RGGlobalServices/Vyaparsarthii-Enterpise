"""Users, shops and OTPs exist before any shop is selected, so this is not a TenantRepository."""
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from modules.auth.models import OtpCode, Shop, User


class AuthRepository:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def lock_phone(self, phone: str) -> None:
        """Serialises sends for one number, including the first one when there is no row to lock yet."""
        await self.db.execute(select(func.pg_advisory_xact_lock(func.hashtext(f"otp:{phone}"))))

    async def get_otp(self, phone: str) -> OtpCode | None:
        """Row-locked, so parallel guesses are checked one at a time."""
        stmt = select(OtpCode).where(OtpCode.phone == phone).with_for_update()
        return (await self.db.execute(stmt.execution_options(populate_existing=True))).scalar_one_or_none()

    async def delete_otp(self, phone: str) -> None:
        await self.db.execute(delete(OtpCode).where(OtpCode.phone == phone))

    async def user_by_phone(self, phone: str) -> User | None:
        return (await self.db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()

    async def get_user(self, user_id: str) -> User | None:
        return await self.db.get(User, user_id)

    async def shops_of(self, user_id: str) -> list[Shop]:
        stmt = select(Shop).where(Shop.owner_id == user_id).order_by(Shop.created_at, Shop.id)
        return list((await self.db.execute(stmt)).scalars().all())

    async def bump_token_version(self, user_id: str) -> None:
        await self.db.execute(
            update(User).where(User.id == user_id)
            .values(token_version=User.token_version + 1)
            .execution_options(synchronize_session=False)
        )
