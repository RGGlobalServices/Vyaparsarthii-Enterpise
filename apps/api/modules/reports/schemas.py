from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import ConfigDict, Field

from core.schemas import OutModel, Page
from modules.expenses.models import ExpenseCategory


class _Range(OutModel):
    """Serialised with the keys "from" and "to"."""

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    from_date: date | None = Field(alias="from")
    to_date: date | None = Field(alias="to")


class CategoryAmount(OutModel):
    category: ExpenseCategory
    amount: Decimal


class ProfitLossOut(_Range):
    sales: Decimal          # sum of grand_total of completed bills
    gst: Decimal            # CGST + SGST collected on those bills
    round_off: Decimal      # already inside sales and net_sales
    net_sales: Decimal      # sales - gst
    cogs: Decimal
    gross_profit: Decimal   # net_sales - cogs
    expenses: list[CategoryAmount]  # "purchase" category excluded (counted through cogs)
    expense_total: Decimal  # sum of the list above
    salary_cost: Decimal
    total_expenses: Decimal  # expense_total + salary_cost
    net_profit: Decimal     # gross_profit - total_expenses


class ValuationItem(OutModel):
    product_id: str
    variant_id: str | None
    batch_id: str | None
    product_name: str
    size: str | None
    color: str | None
    batch_number: str | None
    unit: str
    quantity: Decimal
    cost_price: Decimal
    selling_price: Decimal  # GST inclusive
    cost_value: Decimal
    selling_value: Decimal


class StockValuationOut(Page[ValuationItem]):
    total_cost_value: Decimal     # over all rows, not only this page
    total_selling_value: Decimal


class LedgerRow(OutModel):
    at: datetime
    type: Literal["bill", "bill_cancelled", "purchase", "purchase_cancelled", "payment"]
    reference_id: str       # bill id / purchase id / payment id
    reference: str | None   # bill number, or the payment reference
    debit: Decimal
    credit: Decimal
    balance: Decimal        # running balance after this row


class LedgerOut(_Range):
    """Customer: balance = customer owes shop (debit increases it).
    Supplier: balance = shop owes supplier (credit increases it)."""

    party_id: str
    party_name: str
    opening_balance: Decimal  # carried forward to the start of "from"
    total_debit: Decimal
    total_credit: Decimal
    closing_balance: Decimal
    rows: list[LedgerRow]


class TaxTotals(OutModel):
    taxable_amount: Decimal
    cgst: Decimal
    sgst: Decimal
    total_tax: Decimal


class GstRateRow(TaxTotals):
    gst_rate: Decimal


class HsnRow(TaxTotals):
    hsn_code: str | None


class GstSummaryOut(TaxTotals):
    month: int
    year: int
    by_rate: list[GstRateRow]
    by_hsn: list[HsnRow]
    note: str
