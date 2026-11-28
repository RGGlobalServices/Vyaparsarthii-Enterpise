import { http, path, type Money, type Page, type PageParams } from "./client";

export type StaffRole = "owner" | "manager" | "cashier" | "salesperson" | "helper";
export type SalaryType = "monthly" | "daily" | "hourly";

export interface Staff {
  id: string;
  name: string;
  phone: string | null;
  role: StaffRole;
  salary_type: SalaryType;
  monthly_salary: Money | null;
  daily_rate: Money | null;
  hourly_rate: Money | null;
  joining_date: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface StaffCreateInput {
  name: string;
  role: StaffRole;
  salary_type: SalaryType;
  joining_date: string;
  phone?: string | null;
  monthly_salary?: Money | null;
  daily_rate?: Money | null;
  hourly_rate?: Money | null;
}

/** Omitted fields are unchanged. */
export type StaffUpdateInput = Partial<StaffCreateInput> & { is_active?: boolean };

export const staffApi = {
  list: (params?: PageParams & { role?: StaffRole; is_active?: boolean }) =>
    http.get<Page<Staff>>("/v1/staff", params),
  get: (id: string) => http.get<Staff>(path`/v1/staff/${id}`),
  create: (input: StaffCreateInput) => http.post<Staff>("/v1/staff", input),
  update: (id: string, input: StaffUpdateInput) => http.put<Staff>(path`/v1/staff/${id}`, input),
  delete: (id: string) => http.delete(path`/v1/staff/${id}`),
};
