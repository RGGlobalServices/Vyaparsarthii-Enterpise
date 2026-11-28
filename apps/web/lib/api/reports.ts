import { http, path, type DateRangeParams, type Money, type Page, type PageParams } from "./client";
import type { CategoryAmount } from "./expenses";

export interface ProfitLoss {
  from: string;
  to: string;
  sales: Money;
  gst: Money;
  /** already inside sales and net_sales */
  round_off: Money;
  net_sales: Money;
  cogs: Money;
  gross_profit: Money;
  /** "purchase" category excluded (counted through cogs) */
  expenses: CategoryAmount[];
  expense_total: Money;
  salary_cost: Money;
  total_expenses: Money;
  net_profit: Money;
}

export interface ValuationItem {
  product_id: string;
  variant_id: string | null;
  batch_id: string | null;
  product_name: string;
  size: string | null;
  color: string | null;
  batch_number: string | null;
  unit: string;
  quantity: Money;
  cost_price: Money;
  /** GST inclusive */
  selling_price: Money;
  cost_value: Money;
  selling_value: Money;
}

export interface StockValuation extends Page<ValuationItem> {
  /** totals are over all rows, not only this page */
  total_cost_value: Money;
  total_selling_value: Money;
}

export interface LedgerRow {
  at: string;
  type: "bill" | "bill_cancelled" | "purchase" | "purchase_cancelled" | "payment";
  reference_id: string;
  reference: string | null;
  debit: Money;
  credit: Money;
  balance: Money;
}

/** Customer: balance = customer owes shop. Supplier: balance = shop owes supplier. */
export interface Ledger {
  from: string | null;
  to: string | null;
  party_id: string;
  party_name: string;
  opening_balance: Money;
  total_debit: Money;
  total_credit: Money;
  closing_balance: Money;
  rows: LedgerRow[];
}

export interface TaxTotals {
  taxable_amount: Money;
  cgst: Money;
  sgst: Money;
  total_tax: Money;
}

export interface GstRateRow extends TaxTotals {
  gst_rate: Money;
}

export interface HsnRow extends TaxTotals {
  hsn_code: string | null;
}

export interface GstSummary extends TaxTotals {
  month: number;
  year: number;
  by_rate: GstRateRow[];
  by_hsn: HsnRow[];
  note: string;
}

export const reportsApi = {
  profitLoss: (params: Required<DateRangeParams>) => http.get<ProfitLoss>("/v1/reports/profit-loss", params),
  stockValuation: (params?: PageParams) => http.get<StockValuation>("/v1/reports/stock-valuation", params),
  customerLedger: (customerId: string, params?: DateRangeParams) =>
    http.get<Ledger>(path`/v1/reports/customer-ledger/${customerId}`, params),
  supplierLedger: (supplierId: string, params?: DateRangeParams) =>
    http.get<Ledger>(path`/v1/reports/supplier-ledger/${supplierId}`, params),
  gstSummary: (params: { month: number; year: number }) =>
    http.get<GstSummary>("/v1/reports/gst-summary", params),
};
