"""Integration tests run against a real PostgreSQL database that is WIPED on every test.

Set TEST_DATABASE_URL, e.g. postgresql+asyncpg://postgres@127.0.0.1:5432/vs_test
The database name must contain "test" so a real database can never be wiped.
"""
import asyncio
import os

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
if not URL or "test" not in URL.rsplit("/", 1)[-1]:
    raise RuntimeError("Set TEST_DATABASE_URL to a database whose name contains 'test'")
os.environ.update(
    DATABASE_URL=URL, SECRET_KEY="unit-test-secret-key-0123456789abcdef", ENVIRONMENT="development", OTP_DEBUG="true"
)

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import create_async_engine  # noqa: E402
from sqlalchemy.pool import NullPool  # noqa: E402

import models_registry  # noqa: E402,F401
from core import db as core_db  # noqa: E402
from core.auth import create_token  # noqa: E402
from modules.auth.models import Shop, User  # noqa: E402

# NullPool: every request/loop gets its own connection, so asyncio.run and TestClient can mix.
engine = create_async_engine(URL, poolclass=NullPool)
core_db.SessionLocal.configure(bind=engine)


def run(coro):
    return asyncio.run(coro)


async def _reset():
    async with engine.begin() as c:
        await c.execute(text("DROP SCHEMA public CASCADE"))
        await c.execute(text("CREATE SCHEMA public"))
        await c.run_sync(core_db.Base.metadata.create_all)


@pytest.fixture(autouse=True)
def fresh_db():
    run(_reset())


async def _make_tenant(phone: str, business_type: str):
    async with core_db.SessionLocal() as s:
        user = User(phone=phone, name="Owner")
        s.add(user)
        await s.flush()
        shop = Shop(owner_id=user.id, name=f"Shop {phone}", business_type=business_type)
        s.add(shop)
        await s.commit()
        return user.id, shop.id


@pytest.fixture
def make_tenant():
    """make_tenant("9000000001", "medical") -> (headers, shop_id)"""
    def _make(phone="9000000001", business_type="kirana"):
        user_id, shop_id = run(_make_tenant(phone, business_type))
        headers = {"Authorization": f"Bearer {create_token(user_id, 0, 'access')}", "X-Shop-ID": shop_id}
        return headers, shop_id
    return _make


@pytest.fixture
def client_for():
    """client_for(router_a, router_b) -> TestClient"""
    from core.app import build_app

    clients = []

    def _client(*routers):
        c = TestClient(build_app(list(routers)))
        c.__enter__()
        clients.append(c)
        return c

    yield _client
    for c in clients:
        c.__exit__(None, None, None)
