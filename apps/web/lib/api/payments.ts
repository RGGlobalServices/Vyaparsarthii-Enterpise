import type { PaymentMode, SettlementMode } from "./billing";
import { http, path, type DateRangeParams, type Money, type Page, type PageParams } from "./client";
import type { Ledger } from "./reports";

export interface PaymentCreateInput {
  customer_id: string;
  amount: Money;
  mode: SettlementMode;
  reference?: string | null;
  notes?: string | null;
}

/** Money received from a customer against udhar. */
export interface Payment {
  id: string;
  customer_id: string;
  amount: Money;
  mode: SettlementMode;
  reference: string | null;
  notes: string | null;
  received_at: string;
}

export interface PaymentListParams extends PageParams, DateRangeParams {
  customer_id?: string;
  mode?: PaymentMode;
}

export const paymentsApi = {
  receive: (input: PaymentCreateInput) => http.post<Payment>("/v1/payments", input),
  list: (params?: PaymentListParams) => http.get<Page<Payment>>("/v1/payments", params),
  get: (id: string) => http.get<Payment>(path`/v1/payments/${id}`),
  udhaarHistory: (customerId: string, params?: DateRangeParams) =>
    http.get<Ledger>(path`/v1/customers/${customerId}/udhar-history`, params),
};
