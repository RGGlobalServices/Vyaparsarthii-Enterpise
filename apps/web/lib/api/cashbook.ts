import { http, type DateRangeParams, type Money, type Page, type PageParams } from "./client";

export type CashEntryType = "in" | "out";
export type CashEntrySource = "bill" | "payment" | "expense" | "manual";

export interface CashbookEntry {
  id: string;
  entry_type: CashEntryType;
  /** always positive; entry_type gives the direction */
  amount: Money;
  balance_after: Money;
  source: CashEntrySource;
  reference_id: string | null;
  description: string;
  entry_date: string;
}

export interface CashbookListParams extends PageParams, DateRangeParams {
  entry_type?: CashEntryType;
  source?: CashEntrySource;
}

export interface CashSummary {
  from: string | null;
  to: string | null;
  /** balance carried into "from" (0 without "from") */
  opening_balance: Money;
  total_in: Money;
  total_out: Money;
  closing_balance: Money;
}

export interface CashBalance {
  balance: Money;
  date: string;
  today_in: Money;
  today_out: Money;
}

export interface ManualCashEntryInput {
  entry_type: CashEntryType;
  amount: Money;
  description: string;
}

export const cashbookApi = {
  entries: (params?: CashbookListParams) => http.get<Page<CashbookEntry>>("/v1/cashbook", params),
  summary: (params?: DateRangeParams) => http.get<CashSummary>("/v1/cashbook/summary", params),
  balance: () => http.get<CashBalance>("/v1/cashbook/balance"),
  addManual: (input: ManualCashEntryInput) => http.post<CashbookEntry>("/v1/cashbook/entries", input),
};
