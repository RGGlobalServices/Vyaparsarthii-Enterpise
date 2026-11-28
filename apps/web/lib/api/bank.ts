import { http, path, type DateRangeParams, type Money, type Page, type PageParams } from "./client";

/** credit = money into the account */
export type BankTxnType = "credit" | "debit";

export interface BankAccount {
  id: string;
  account_name: string;
  bank_name: string;
  account_number: string;
  ifsc: string | null;
  opening_balance: Money;
  current_balance: Money;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface BankAccountCreateInput {
  account_name: string;
  bank_name: string;
  /** 4 to 34 letters or digits */
  account_number: string;
  ifsc?: string | null;
  opening_balance?: Money;
}

export type BankAccountUpdateInput = Partial<Omit<BankAccountCreateInput, "opening_balance">>;

export interface BankTransaction {
  id: string;
  account_id: string;
  txn_type: BankTxnType;
  amount: Money;
  /** running balance in the order entries were recorded */
  balance_after: Money;
  txn_date: string;
  description: string;
  reference: string | null;
  created_at: string;
}

export interface BankTransactionInput {
  account_id: string;
  txn_type: BankTxnType;
  amount: Money;
  /** omitted = today */
  txn_date?: string | null;
  description: string;
  reference?: string | null;
}

export const bankApi = {
  accounts: {
    list: (params?: PageParams & { is_active?: boolean }) =>
      http.get<Page<BankAccount>>("/v1/bank/accounts", params),
    get: (id: string) => http.get<BankAccount>(path`/v1/bank/accounts/${id}`),
    create: (input: BankAccountCreateInput) => http.post<BankAccount>("/v1/bank/accounts", input),
    update: (id: string, input: BankAccountUpdateInput) =>
      http.put<BankAccount>(path`/v1/bank/accounts/${id}`, input),
    delete: (id: string) => http.delete(path`/v1/bank/accounts/${id}`),
  },
  transactions: {
    create: (input: BankTransactionInput) => http.post<BankTransaction>("/v1/bank/transactions", input),
    list: (params?: PageParams & DateRangeParams & { account_id?: string }) =>
      http.get<Page<BankTransaction>>("/v1/bank/transactions", params),
  },
};
