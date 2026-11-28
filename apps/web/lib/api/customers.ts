import type { BillStatus, PaymentMode } from "./billing";
import { http, path, type Money, type Page, type PageParams } from "./client";
import type { Party, PartyCreateInput, PartyListParams, PartyUpdateInput } from "./suppliers";

export interface Customer extends Party {
  /** what the customer owes; negative = the shop holds credit for them */
  udhar_balance: Money;
}

export interface CustomerTransaction {
  type: "bill" | "payment";
  id: string;
  at: string;
  /** bill number, or the payment's reference */
  reference: string | null;
  /** bill grand total, or amount received */
  amount: Money;
  /** bills only */
  amount_paid: Money | null;
  /** bills only: the udhar part */
  amount_due: Money | null;
  /** bills only; cancelled bills are listed too */
  status: BillStatus | null;
  /** null on a split-payment bill */
  payment_mode: PaymentMode | null;
  notes: string | null;
}

export interface CustomerTransactions extends Page<CustomerTransaction> {
  opening_balance: Money;
  udhar_balance: Money;
}

export const customersApi = {
  list: (params?: PartyListParams) => http.get<Page<Customer>>("/v1/customers", params),
  get: (id: string) => http.get<Customer>(path`/v1/customers/${id}`),
  create: (input: PartyCreateInput) => http.post<Customer>("/v1/customers", input),
  update: (id: string, input: PartyUpdateInput) => http.put<Customer>(path`/v1/customers/${id}`, input),
  patch: (id: string, input: PartyUpdateInput) => http.patch<Customer>(path`/v1/customers/${id}`, input),
  delete: (id: string) => http.delete(path`/v1/customers/${id}`),
  transactions: (id: string, params?: PageParams) =>
    http.get<CustomerTransactions>(path`/v1/customers/${id}/transactions`, params),
};
