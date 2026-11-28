import type { SettlementMode } from "./billing";
import { http, path, type DateRangeParams, type Money, type Page, type PageParams } from "./client";

export type ExpenseCategory =
  | "rent" | "salary" | "electricity" | "water" | "internet"
  | "maintenance" | "purchase" | "transport" | "marketing" | "misc";
export type ExpensePaymentMode = SettlementMode;

export interface ExpenseCreateInput {
  category: ExpenseCategory;
  amount: Money;
  payment_mode: ExpensePaymentMode;
  /** omitted = today */
  expense_date?: string | null;
  vendor?: string | null;
  description?: string | null;
}

export interface ExpenseUpdateInput {
  category?: ExpenseCategory;
  amount?: Money;
  payment_mode?: ExpensePaymentMode;
  expense_date?: string;
  vendor?: string | null;
  description?: string | null;
}

export interface Expense {
  id: string;
  category: ExpenseCategory;
  amount: Money;
  payment_mode: ExpensePaymentMode;
  expense_date: string;
  vendor: string | null;
  description: string | null;
  created_at: string;
  updated_at: string;
}

export interface ExpenseListParams extends PageParams, DateRangeParams {
  category?: ExpenseCategory;
  payment_mode?: ExpensePaymentMode;
}

export interface CategoryAmount {
  category: ExpenseCategory;
  amount: Money;
}

export interface ExpenseMonthSummary {
  month: number;
  year: number;
  total: Money;
  by_category: CategoryAmount[];
}

export const expensesApi = {
  create: (input: ExpenseCreateInput) => http.post<Expense>("/v1/expenses", input),
  list: (params?: ExpenseListParams) => http.get<Page<Expense>>("/v1/expenses", params),
  get: (id: string) => http.get<Expense>(path`/v1/expenses/${id}`),
  update: (id: string, input: ExpenseUpdateInput) => http.put<Expense>(path`/v1/expenses/${id}`, input),
  delete: (id: string) => http.delete(path`/v1/expenses/${id}`),
  monthSummary: (params: { month: number; year: number }) =>
    http.get<ExpenseMonthSummary>("/v1/expenses/summary/month", params),
};
