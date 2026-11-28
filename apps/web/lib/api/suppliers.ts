import { http, path, type Money, type Page, type PageParams } from "./client";

/** Contact fields shared by suppliers and customers. */
export interface Party {
  id: string;
  name: string;
  phone: string | null;
  email: string | null;
  gstin: string | null;
  address: string | null;
  opening_balance: Money;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface PartyCreateInput {
  name: string;
  phone?: string | null;
  email?: string | null;
  gstin?: string | null;
  address?: string | null;
  opening_balance?: Money;
}

export type PartyUpdateInput = Partial<Omit<PartyCreateInput, "opening_balance">>;

export interface PartyListParams extends PageParams {
  search?: string;
  /** default true */
  is_active?: boolean;
}

export interface Supplier extends Party {
  /** what the shop owes */
  balance: Money;
}

export const suppliersApi = {
  list: (params?: PartyListParams) => http.get<Page<Supplier>>("/v1/suppliers", params),
  get: (id: string) => http.get<Supplier>(path`/v1/suppliers/${id}`),
  create: (input: PartyCreateInput) => http.post<Supplier>("/v1/suppliers", input),
  update: (id: string, input: PartyUpdateInput) => http.put<Supplier>(path`/v1/suppliers/${id}`, input),
  patch: (id: string, input: PartyUpdateInput) => http.patch<Supplier>(path`/v1/suppliers/${id}`, input),
  delete: (id: string) => http.delete(path`/v1/suppliers/${id}`),
};
