import { http, path, type Page, type PageParams } from "./client";

/** leave and holiday are paid */
export type AttendanceStatus = "present" | "absent" | "leave" | "holiday";

/** Replaces the whole record for (staff_id, date): omitted optional fields become null. */
export interface AttendanceMarkInput {
  staff_id: string;
  date: string;
  status: AttendanceStatus;
  /** shop local time HH:MM[:SS], no timezone */
  check_in?: string | null;
  check_out?: string | null;
  notes?: string | null;
}

export interface Attendance {
  id: string;
  staff_id: string;
  date: string;
  status: AttendanceStatus;
  check_in: string | null;
  check_out: string | null;
  notes: string | null;
  created_at: string;
  updated_at: string;
}

export interface AttendanceListParams extends PageParams {
  staff_id?: string;
  /** needs year */
  month?: number;
  year?: number;
}

export interface AttendanceMonthReport {
  staff_id: string;
  month: number;
  year: number;
  present: number;
  absent: number;
  leave: number;
  holiday: number;
  records: Attendance[];
}

export const attendanceApi = {
  mark: (input: AttendanceMarkInput) => http.post<Attendance>("/v1/attendance", input),
  list: (params?: AttendanceListParams) => http.get<Page<Attendance>>("/v1/attendance", params),
  monthReport: (staffId: string, params: { month: number; year: number }) =>
    http.get<AttendanceMonthReport>(path`/v1/attendance/staff/${staffId}/month`, params),
};
