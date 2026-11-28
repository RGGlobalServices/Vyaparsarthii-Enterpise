import { http, path, type Money, type Page, type PageParams } from "./client";
import type { ExpensePaymentMode } from "./expenses";

export type SalaryStatus = "draft" | "paid";

export interface SalaryGenerateInput {
  month: number;
  year: number;
  deductions?: Money;
  notes?: string | null;
}

export interface SalaryRecord {
  id: string;
  staff_id: string;
  month: number;
  year: number;
  days_worked: Money;
  total_hours: Money;
  gross_salary: Money;
  deductions: Money;
  advances_deducted: Money;
  net_salary: Money;
  status: SalaryStatus;
  payment_mode: ExpensePaymentMode | null;
  paid_at: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface SalaryListParams extends PageParams {
  staff_id?: string;
  month?: number;
  year?: number;
  status?: SalaryStatus;
}

export const salaryApi = {
  generate: (staffId: string, input: SalaryGenerateInput) =>
    http.post<SalaryRecord>(path`/v1/salary/generate/${staffId}`, input),
  list: (params?: SalaryListParams) => http.get<Page<SalaryRecord>>("/v1/salary", params),
  markPaid: (id: string, paymentMode: ExpensePaymentMode) =>
    http.put<SalaryRecord>(path`/v1/salary/${id}/mark-paid`, { payment_mode: paymentMode }),
};
