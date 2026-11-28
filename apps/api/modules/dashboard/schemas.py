from decimal import Decimal

from core.schemas import OutModel
from modules.reports.schemas import _Range


class TopProduct(OutModel):
    product_id: str
    name: str
    quantity: Decimal
    revenue: Decimal  # GST inclusive, before bill round-off


class LowStockAlert(OutModel):
    product_id: str
    name: str
    stock: Decimal
    min_stock: Decimal


class DashboardOut(_Range):
    """Sales, expenses and profit mean the same as in /reports/profit-loss."""

    total_sales: Decimal
    total_purchases: Decimal  # active purchases by bill_date
    total_expenses: Decimal  # expenses (without "purchase") + salary
    net_profit: Decimal
    cash_in_hand: Decimal  # now, not per range
    pending_udhar: Decimal  # now: sum of positive customer balances
    top_products: list[TopProduct]  # top 5 in the range by revenue
    low_stock_alerts: list[LowStockAlert]  # now: worst 20 active products with a min_stock set
