from datetime import date

from sqlalchemy import func

from sqlalchemy.ext.asyncio import AsyncSession

from core.clock import day_bounds
from core.db import ZERO
from core.errors import AppError
from core.money import money
from modules.attendance.repository import month_bounds
from modules.billing.models import BillItem, BillStatus
from modules.customers.models import Customer
from modules.purchases.models import PurchaseStatus
from modules.reports.repository import ReportRepository
from modules.suppliers.models import Supplier

GST_NOTE = "Intra-state supplies only (CGST + SGST). Bill round-off is excluded."
# Order of events sharing a timestamp (a purchase and its first payment commit together).
_CHARGE, _PAYMENT, _REVERSAL = 0, 1, 2


def check_range(start: date | None, end: date | None) -> None:
    # The year guard keeps day_bounds from overflowing into a 500.
    if any(d is not None and not 1900 <= d.year <= 9000 for d in (start, end)):
        raise AppError("Date is out of range")
    if start and end and start > end:
        raise AppError("'from' must be on or before 'to'")


def _event(at, rank, kind, reference_id, reference, debit=ZERO, credit=ZERO) -> tuple:
    row = {"at": at, "type": kind, "reference_id": reference_id, "reference": reference,
           "debit": debit, "credit": credit}
    return (at, rank, reference_id), row


def build_ledger(opening, events: list[tuple], start: date | None, end: date | None, sign: int) -> dict:
    """sign +1: debit raises the balance (customer). -1: credit raises it (supplier)."""
    lo = day_bounds(start)[0] if start else None
    hi = day_bounds(end)[1] if end else None
    balance = brought = opening
    rows = []
    for _, row in sorted(events, key=lambda e: e[0]):
        if hi and row["at"] >= hi:
            break
        balance += sign * (row["debit"] - row["credit"])
        if lo and row["at"] < lo:
            brought = balance
        else:
            rows.append({**row, "balance": balance})
    return {
        "from": start, "to": end, "opening_balance": brought, "closing_balance": balance, "rows": rows,
        "total_debit": sum((r["debit"] for r in rows), ZERO),
        "total_credit": sum((r["credit"] for r in rows), ZERO),
    }


class ReportService:
    def __init__(self, db: AsyncSession, shop_id: str):
        self.repo = ReportRepository(db, shop_id)

    async def profit_loss(self, start: date, end: date) -> dict:
        """See modules/reports/repository.py for definitions. The dashboard uses this too."""
        check_range(start, end)
        totals = await self.repo.sales_totals(start, end)
        sales, gst = money(totals.sales), money(totals.gst)
        cogs = money(await self.repo.cogs(start, end))
        expenses = [
            {"category": r.category, "amount": money(r.amount)}
            for r in await self.repo.expenses_by_category(start, end)
        ]
        expense_total = sum((e["amount"] for e in expenses), ZERO)
        salary = money(await self.repo.salary_cost(start, end))
        net_sales = sales - gst
        return {
            "from": start, "to": end, "sales": sales, "gst": gst, "round_off": money(totals.round_off),
            "net_sales": net_sales, "cogs": cogs, "gross_profit": net_sales - cogs,
            "expenses": expenses, "expense_total": expense_total, "salary_cost": salary,
            "total_expenses": expense_total + salary,
            "net_profit": net_sales - cogs - expense_total - salary,
        }

    async def stock_valuation(self, page: int, page_size: int) -> dict:
        rows, totals = await self.repo.valuation(page, page_size)
        return {
            "items": rows, "total": totals.total, "page": page, "page_size": page_size,
            "total_cost_value": money(totals.cost), "total_selling_value": money(totals.selling),
        }

    async def customer_ledger(self, customer_id: str, start: date | None, end: date | None) -> dict:
        check_range(start, end)
        customer = await self.repo.require(customer_id, model=Customer)
        events = []
        for bill in await self.repo.customer_bills(customer_id):
            events.append(_event(bill.billed_at, _CHARGE, "bill", bill.id, bill.bill_number,
                                 debit=bill.amount_due))
            if bill.status == BillStatus.CANCELLED:
                events.append(_event(bill.cancelled_at or bill.updated_at, _REVERSAL, "bill_cancelled",
                                     bill.id, bill.bill_number, credit=bill.amount_due))
        for p in await self.repo.customer_payments(customer_id):
            events.append(_event(p.received_at, _PAYMENT, "payment", p.id, p.reference, credit=p.amount))
        ledger = build_ledger(customer.opening_balance, events, start, end, sign=1)
        return {"party_id": customer.id, "party_name": customer.name, **ledger}

    async def supplier_ledger(self, supplier_id: str, start: date | None, end: date | None) -> dict:
        """Purchases are dated by created_at (not bill_date). Purchase has no cancelled_at, so a
        cancellation is dated by updated_at; a later edit of a cancelled purchase would move it."""
        check_range(start, end)
        supplier = await self.repo.require(supplier_id, model=Supplier)
        events = []
        for p in await self.repo.supplier_purchases(supplier_id):
            events.append(_event(p.created_at, _CHARGE, "purchase", p.id, p.bill_number, credit=p.total))
            if p.status == PurchaseStatus.CANCELLED:
                events.append(_event(p.updated_at, _REVERSAL, "purchase_cancelled", p.id, p.bill_number,
                                     debit=p.total))
        for pay in await self.repo.supplier_payments(supplier_id):
            events.append(_event(pay.paid_at, _PAYMENT, "payment", pay.id, pay.reference, debit=pay.amount))
        ledger = build_ledger(supplier.opening_balance, events, start, end, sign=-1)
        return {"party_id": supplier.id, "party_name": supplier.name, **ledger}

    async def gst_summary(self, month: int, year: int) -> dict:
        start, end = month_bounds(month, year)

        def taxed(r, **key):
            return {**key, "taxable_amount": money(r.taxable_amount), "cgst": money(r.cgst),
                    "sgst": money(r.sgst), "total_tax": money(r.cgst + r.sgst)}

        by_rate = [taxed(r, gst_rate=r.gst_rate)
                   for r in await self.repo.gst_grouped(start, end, BillItem.gst_rate)]
        # blank and missing HSN codes are one bucket
        hsn = func.nullif(BillItem.hsn_code, "").label("hsn_code")
        by_hsn = [taxed(r, hsn_code=r.hsn_code) for r in await self.repo.gst_grouped(start, end, hsn)]
        totals = {
            k: sum((r[k] for r in by_rate), ZERO) for k in ("taxable_amount", "cgst", "sgst", "total_tax")
        }
        return {"month": month, "year": year, "by_rate": by_rate, "by_hsn": by_hsn, "note": GST_NOTE, **totals}
