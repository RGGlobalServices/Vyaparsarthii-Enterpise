import models_registry  # noqa: F401
from core.app import build_app
from modules.advances.routes import router as advances_router
from modules.attendance.routes import router as attendance_router
from modules.auth.routes import router as auth_router
from modules.bank.routes import router as bank_router
from modules.billing.routes import router as billing_router
from modules.cashbook.routes import router as cashbook_router
from modules.customers.routes import router as customers_router
from modules.dashboard.routes import router as dashboard_router
from modules.expenses.routes import router as expenses_router
from modules.payments.routes import router as payments_router
from modules.products.routes import router as products_router
from modules.purchases.routes import router as purchases_router
from modules.reports.routes import router as reports_router
from modules.salary.routes import router as salary_router
from modules.staff.routes import router as staff_router
from modules.suppliers.routes import router as suppliers_router

app = build_app([
    auth_router,
    products_router,
    suppliers_router,
    customers_router,
    billing_router,
    purchases_router,
    payments_router,
    expenses_router,
    cashbook_router,
    bank_router,
    staff_router,
    attendance_router,
    salary_router,
    advances_router,
    dashboard_router,
    reports_router,
])
