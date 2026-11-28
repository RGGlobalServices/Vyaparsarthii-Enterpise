import { http, path, type DateRangeParams, type Money, type Page, type PageParams } from "./client";

export type PaymentMode = "cash" | "upi" | "card" | "bank_transfer" | "cheque" | "credit";
/** A way money actually moves: everything except udhar. */
export type SettlementMode = Exclude<PaymentMode, "credit">;
export type BillStatus = "completed" | "cancelled";

export interface BillItemInput {
  product_id: string;
  variant_id?: string | null;
  /** omitted on a batch product = first-expiry-first-out */
  batch_id?: string | null;
  quantity: Money;
  /** GST-inclusive unit price; omitted = catalogue price */
  selling_price?: Money | null;
  /** amount off the whole line */
  discount?: Money;
}

export interface BillPaymentInput {
  mode: PaymentMode;
  amount: Money;
  reference?: string | null;
}

/** Exactly one of payment_mode or payments. */
export type BillCreateInput = {
  items: BillItemInput[];
  customer_id?: string | null;
  notes?: string | null;
} & (
  | { payment_mode: PaymentMode; payments?: null }
  | { payments: BillPaymentInput[]; payment_mode?: null }
);

export interface BillItem {
  id: string;
  line_no: number;
  product_id: string;
  variant_id: string | null;
  batch_id: string | null;
  product_name: string;
  hsn_code: string | null;
  quantity: Money;
  selling_price: Money;
  discount: Money;
  gst_rate: Money;
  taxable_amount: Money;
  cgst: Money;
  sgst: Money;
  total: Money;
  cost_price: Money;
}

export interface BillPayment {
  id: string;
  mode: PaymentMode;
  amount: Money;
  reference: string | null;
}

export interface BillSummary {
  id: string;
  bill_number: string;
  customer_id: string | null;
  status: BillStatus;
  /** null = split payment */
  payment_mode: PaymentMode | null;
  subtotal: Money;
  discount_total: Money;
  taxable_amount: Money;
  cgst_total: Money;
  sgst_total: Money;
  tax_total: Money;
  round_off: Money;
  grand_total: Money;
  amount_paid: Money;
  amount_due: Money;
  notes: string | null;
  billed_at: string;
  cancelled_at: string | null;
}

export interface Bill extends BillSummary {
  items: BillItem[];
  payments: BillPayment[];
}

export interface BillListParams extends PageParams, DateRangeParams {
  search?: string;
  customer_id?: string;
  status?: BillStatus;
  payment_mode?: PaymentMode;
}

export interface TodaySummary {
  date: string;
  bill_count: number;
  total_sales: Money;
  by_mode: Record<PaymentMode, Money>;
}

export const billingApi = {
  create: (input: BillCreateInput) => http.post<Bill>("/v1/bills", input),
  list: (params?: BillListParams) => http.get<Page<BillSummary>>("/v1/bills", params),
  get: (id: string) => http.get<Bill>(path`/v1/bills/${id}`),
  cancel: (id: string) => http.post<Bill>(path`/v1/bills/${id}/cancel`),
  todaySummary: () => http.get<TodaySummary>("/v1/bills/today-summary"),
};
