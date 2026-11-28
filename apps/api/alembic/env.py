import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from core.config import get_settings
from core.db import Base
from modules.advances.models import Advance  # noqa: F401
from modules.attendance.models import Attendance  # noqa: F401
from modules.auth.models import OtpCode, Shop, User  # noqa: F401
from modules.bank.models import BankAccount, BankTransaction  # noqa: F401
from modules.billing.models import Bill, BillItem, BillPayment  # noqa: F401
from modules.cashbook.models import CashbookEntry  # noqa: F401
from modules.customers.models import Customer  # noqa: F401
from modules.expenses.models import Expense  # noqa: F401
from modules.payments.models import Payment  # noqa: F401
from modules.products.models import Category, Product, ProductBatch, ProductVariant  # noqa: F401
from modules.purchases.models import Purchase, PurchaseItem, PurchasePayment  # noqa: F401
from modules.salary.models import SalaryRecord  # noqa: F401
from modules.staff.models import Staff  # noqa: F401
from modules.suppliers.models import Supplier  # noqa: F401

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

target_metadata = Base.metadata
url = get_settings().DATABASE_URL


def _skip_report_indexes(obj, name, type_, reflected, compare_to) -> bool:
    return not (type_ == "index" and (name or "").startswith("ix_report_"))


def run_offline() -> None:
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def _run(connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, compare_type=True,
        include_object=context.config.attributes.get("include_object") or _skip_report_indexes,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_online() -> None:
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    run_offline()
else:
    asyncio.run(run_online())
