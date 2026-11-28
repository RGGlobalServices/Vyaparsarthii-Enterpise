from dataclasses import dataclass

from fastapi import Depends, Header, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.auth import decode_token
from core.db import get_db
from core.errors import Forbidden, Unauthorized
from modules.auth.models import Shop, User

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    shop_id: str


async def get_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: AsyncSession = Depends(get_db),
) -> User:
    if creds is None:
        raise Unauthorized("Not authenticated")
    claims = decode_token(creds.credentials, "access")
    user = await db.get(User, claims["sub"])
    if user is None or not user.is_active or user.token_version != claims.get("ver"):
        raise Unauthorized("Session is no longer valid")
    return user


async def get_current_user(
    user: User = Depends(get_user),
    db: AsyncSession = Depends(get_db),
    x_shop_id: str | None = Header(default=None, alias="X-Shop-ID"),
) -> CurrentUser:
    """The shop id is only trusted after checking that this user owns it."""
    stmt = select(Shop.id).where(Shop.owner_id == user.id)
    stmt = stmt.where(Shop.id == x_shop_id) if x_shop_id else stmt.order_by(Shop.created_at, Shop.id)
    shop_id = (await db.execute(stmt.limit(1))).scalar_one_or_none()
    if shop_id is None:
        raise Forbidden("You do not have access to this shop")
    return CurrentUser(user_id=user.id, shop_id=shop_id)


@dataclass(frozen=True)
class Pagination:
    page: int
    page_size: int


def pagination(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> Pagination:
    return Pagination(page, page_size)
