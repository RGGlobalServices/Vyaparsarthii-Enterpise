import type { SettlementMode } from "./billing";
import { http, path, type DateRangeParams, type Money, type Page, type PageParams } from "./client";

export type PurchasePaymentStatus = "paid" | "partial" | "unpaid";
export type PurchaseStatus = "active" | "cancelled";

export interface PurchaseItemInput {
  product_id: string;
  variant_id?: string | null;
  quantity: Money;
  purchase_price: Money;
  mrp?: Money | null;
  /** required on batch products */
  batch_number?: string | null;
  mfg_date?: string | null;
  expiry_date?: string | null;
}

export interface PurchaseCreateInput {
  supplier_id: string;
  bill_number: string;
  bill_date: string;
  items: PurchaseItemInput[];
  amount_paid?: Money;
  /** required when amount_paid is above 0 */
  payment_mode?: SettlementMode | null;
  payment_reference?: string | null;
  notes?: string | null;
}

export interface PurchasePaymentInput {
  amount: Money;
  mode: SettlementMode;
  reference?: string | null;
}

export interface PurchaseItem {
  id: string;
  product_id: string;
  variant_id: string | null;
  batch_id: string | null;
  quantity: Money;
  purchase_price: Money;
  mrp: Money | null;
  batch_number: string | null;
  mfg_date: string | null;
  expiry_date: string | null;
  total: Money;
}

export interface PurchasePayment {
  id: string;
  amount: Money;
  mode: SettlementMode;
  reference: string | null;
  paid_at: string;
}

export interface PurchaseSummary {
  id: string;
  supplier_id: string;
  bill_number: string;
  bill_date: string;
  total: Money;
  amount_paid: Money;
  amount_due: Money;
  payment_status: PurchasePaymentStatus;
  status: PurchaseStatus;
  notes: string | null;
  created_at: string;
}

export interface Purchase extends PurchaseSummary {
  items: PurchaseItem[];
  payments: PurchasePayment[];
}

export interface PurchaseListParams extends PageParams, DateRangeParams {
  search?: string;
  supplier_id?: string;
  status?: PurchaseStatus;
  payment_status?: PurchasePaymentStatus;
}

export const purchasesApi = {
  create: (input: PurchaseCreateInput) => http.post<Purchase>("/v1/purchases", input),
  list: (params?: PurchaseListParams) => http.get<Page<PurchaseSummary>>("/v1/purchases", params),
  get: (id: string) => http.get<Purchase>(path`/v1/purchases/${id}`),
  cancel: (id: string) => http.post<Purchase>(path`/v1/purchases/${id}/cancel`),
  recordPayment: (id: string, input: PurchasePaymentInput) =>
    http.post<Purchase>(path`/v1/purchases/${id}/record-payment`, input),
};
