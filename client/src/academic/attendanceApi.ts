// Data for the Attendance screens, read from the Django API (/api/attendance/daily/...).
import { API_BASE, apiFetch } from '../services/api';

export type DayCode = 'P' | 'A' | 'L' | 'H';

export interface StudentOverview {
  date: string;
  total_students: number;
  present: number;
  absent: number;
  leave: number;
  holiday: number;
  not_marked: number;
  percent_of_total: number;
  percent_of_marked: number;
  by_standard: { standard: string; sections: number; students: number; marked: number; present: number; percent_present: number }[];
  by_section: { class_id: number; code: string; name: string; standard: string; stream: string; section: string; students: number; marked: number; present: number; percent_present: number }[];
}

export interface StudentRow { id: number; name: string; class_id: number; class_code: string; class_name: string; roll_number: number; status: DayCode | null }

export interface StaffOverview {
  date: string;
  range: string;
  start: string;
  staff_type: string;
  total_staff: number;
  average_percent_present: number;
  present: number;
  leave: number;
  absent: number;
  last_7_days: { date: string; present: number; leave: number; absent: number }[];
  staff: { id: number; name: string; employee_code: string; department: string; present: number; leave: number; absent: number; percent_present: number }[];
}

export interface StaffRow { id: number; name: string; employee_code: string; department: string; staff_type: string; status: DayCode | null }

interface Paged<T> { count: number; next: string | null; results: T[] }

export const isoDate = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

/** The last working day (Sunday is a holiday). */
export const prevWorkday = () => {
  const d = new Date();
  if (d.getDay() === 0) d.setDate(d.getDate() - 1);
  return d;
};

const qs = (params: Record<string, string>) => new URLSearchParams(params).toString();

export const getStudentOverview = (date: string) =>
  apiFetch<StudentOverview>(`/attendance/daily/students/overview?${qs({ date })}`);

export const getStaffOverview = (date: string, range: string, staffType: string) =>
  apiFetch<StaffOverview>(`/attendance/daily/staff/overview?${qs({ date, range, staff_type: staffType })}`);

/** Every student matching the filters, following the pages (50 per page). */
export async function fetchAllStudents(params: Record<string, string>): Promise<StudentRow[]> {
  const out: StudentRow[] = [];
  for (let page = 1; ; page++) {
    const r = await apiFetch<Paged<StudentRow>>(`/attendance/daily/students?${qs({ ...params, page_size: '50', page: String(page) })}`);
    out.push(...r.results);
    if (!r.next) break;
  }
  return out;
}

/** Every staff member matching the filters, following the pages. */
export async function fetchAllStaff(params: Record<string, string>): Promise<StaffRow[]> {
  const out: StaffRow[] = [];
  for (let page = 1; ; page++) {
    const r = await apiFetch<Paged<StaffRow>>(`/attendance/daily/staff?${qs({ ...params, page_size: '50', page: String(page) })}`);
    out.push(...r.results);
    if (!r.next) break;
  }
  return out;
}

export const saveStudentMarks = (date: string, entries: { student: number; status: DayCode }[]) =>
  apiFetch<{ saved: number }>('/attendance/daily/students/mark', { method: 'PUT', body: JSON.stringify({ date, entries }) });

export const saveStaffMarks = (date: string, entries: { teacher: number; status: DayCode }[]) =>
  apiFetch<{ saved: number }>('/attendance/daily/staff/mark', { method: 'PUT', body: JSON.stringify({ date, entries }) });

export interface LeaderRow { rank: number; id: number; name: string; class_code: string; roll_number: number; present: number; leave: number; absent: number; marked: number; percent_present: number }
export interface Leaderboard { from: string; to: string; students: LeaderRow[] }

/** Students ranked by attendance over a date range, in one query. */
export const getStudentLeaderboard = (from: string, to: string) =>
  apiFetch<Leaderboard>(`/attendance/daily/students/leaderboard?${qs({ from, to })}`);

/** The leaderboard path for a CSV download (the whole list, or one student when student is given). */
export const leaderboardCsvPath = (from: string, to: string, student?: number) =>
  `/attendance/daily/students/leaderboard?${qs({ from, to, format: 'csv', ...(student != null ? { student: String(student) } : {}) })}`;

/** Download a CSV from the API. It goes straight to fetch so the session cookie is sent and the file is saved. */
export async function downloadCsv(path: string, filename: string): Promise<void> {
  const res = await fetch(`${API_BASE}${path}`, { credentials: 'include' });
  if (!res.ok) throw new Error(`Download failed (${res.status})`);
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
