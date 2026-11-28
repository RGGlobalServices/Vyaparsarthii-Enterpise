"""Import every model once so Base.metadata is complete."""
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
