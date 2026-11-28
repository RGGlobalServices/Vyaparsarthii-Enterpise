import { http, path, type Money, type Page, type PageParams } from "./client";
import type { ExpensePaymentMode } from "./expenses";

export type RepaymentStatus = "pending" | "partial" | "fully_repaid";

export interface AdvanceCreateInput {
  staff_id: string;
  amount: Money;
  date: string;
  payment_mode: ExpensePaymentMode;
  reason?: string | null;
}

export type AdvanceUpdateInput = Partial<Omit<AdvanceCreateInput, "staff_id">>;

export interface Advance {
  id: string;
  staff_id: string;
  amount: Money;
  repaid_amount: Money;
  date: string;
  reason: string | null;
  payment_mode: ExpensePaymentMode;
  repayment_status: RepaymentStatus;
  created_at: string;
  updated_at: string;
}

export interface StaffAdvanceListParams extends PageParams {
  repayment_status?: RepaymentStatus;
}

export const advancesApi = {
  list: (params?: StaffAdvanceListParams & { staff_id?: string }) =>
    http.get<Page<Advance>>("/v1/advances", params),
  get: (id: string) => http.get<Advance>(path`/v1/advances/${id}`),
  create: (input: AdvanceCreateInput) => http.post<Advance>("/v1/advances", input),
  update: (id: string, input: AdvanceUpdateInput) => http.put<Advance>(path`/v1/advances/${id}`, input),
  delete: (id: string) => http.delete(path`/v1/advances/${id}`),
  staffAdvances: (staffId: string, params?: StaffAdvanceListParams) =>
    http.get<Page<Advance>>(path`/v1/staff/${staffId}/advances`, params),
};
