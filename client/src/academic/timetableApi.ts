// Classes, section plans and faculty for the timetable generator, read live from the Django API.
import { apiFetch } from '../services/api';

export interface ClassRow { id: number; name: string; code: string; academic_year: string; standard: string; stream: string; section: string; student_count: number }
export interface PlanStaff { id: number; name: string; employee_code: string }
export interface PlanTeacher { id: number; name: string; employee_code: string }
export interface PlanSubject {
  id: number;
  name: string;
  code: string;
  kind: 'core' | 'language';
  weekly_periods: number;
  track1: PlanTeacher | null;
  track2: PlanTeacher | null;
  faculty: PlanTeacher[];
  // For a language: the faculty of every language in its block (Kannada, Hindi, Sanskrit). Null otherwise.
  block?: { name: string; faculty: PlanTeacher[] }[] | null;
}
export interface FacultyRow { id: number; employee_code: string; full_name: string; department: string; staff_type: string }

interface Paged<T> { count: number; next: string | null; results: T[] }

/** Every row of a paginated list (50 per page). The first page says how many there are, then the rest load together. */
async function allPages<T>(path: string, params: Record<string, string> = {}): Promise<T[]> {
  const query = (page: number) => new URLSearchParams({ ...params, page_size: '50', page: String(page) }).toString();
  const first = await apiFetch<Paged<T> | T[]>(`${path}?${query(1)}`);
  if (Array.isArray(first)) return first;
  const pages = Math.ceil(first.count / 50);
  const rest = pages > 1
    ? await Promise.all(Array.from({ length: pages - 1 }, (_, i) => apiFetch<Paged<T>>(`${path}?${query(i + 2)}`)))
    : [];
  return [...first.results, ...rest.flatMap((r) => r.results)];
}

export const getClasses = () => allPages<ClassRow>('/academics/classes');

export const getSectionPlan = (classId: number) =>
  apiFetch<PlanSubject[]>(`/academics/section-plan?school_class=${classId}`);

export type PlanInput = { subject: number; weekly_periods: number; track1_teacher: number | null; track2_teacher: number | null };
export const saveSectionPlan = (classId: number, plan: PlanInput[]) =>
  apiFetch<{ saved: number }>('/academics/section-plan', { method: 'PUT', body: JSON.stringify({ school_class: classId, plan }) });

export const getAllTeachers = () => allPages<FacultyRow>('/academics/teachers', { staff_type: 'TEACHING' });

export const getFacultyByDepartment = (department: string) => allPages<FacultyRow>('/academics/teachers', { department });

export interface EntryRow { id: number; school_class: number; subject: number; subject_name: string; teacher: number | null; teacher_name: string | null; room: number | null; room_name: string | null; day_of_week: string; period_number: number }
export interface PeriodRow { number: number; start: string; end: string }
export interface WorkloadRow { department: string; periods: number; hours: number; teachers: number; periods_per_teacher: number; share: number }
export interface Workload { total_periods: number; total_hours: number; rows: WorkloadRow[] }

/** The saved timetable for one class (or every class when classId is omitted). */
export const getEntries = (classId?: number) => allPages<EntryRow>('/timetable/', classId ? { school_class: String(classId) } : {});
export const getPeriods = () => apiFetch<PeriodRow[]>('/timetable/periods');
export const getWorkload = (minutes = 50) => apiFetch<Workload>(`/timetable/workload?period_minutes=${minutes}`);
export const generateTimetable = () => apiFetch<{ task_id: string }>('/timetable/generate', { method: 'POST', body: JSON.stringify({}) });

// Saved timetable versions. Each generate saves a timestamped copy; a frozen version blocks changes.
export interface VersionRow { id: number; label: string; created_at: string; is_live: boolean; is_frozen: boolean; entry_count: number }
export const getVersions = () => apiFetch<VersionRow[]>('/timetable/versions');
export const saveCurrentVersion = (label = '') =>
  apiFetch<VersionRow>('/timetable/versions', { method: 'POST', body: JSON.stringify({ label }) });
export const versionAction = (id: number, action: 'freeze' | 'unfreeze' | 'activate' | 'rename' | 'delete') =>
  apiFetch<VersionRow>(`/timetable/versions/${id}/${action}`, { method: 'POST', body: JSON.stringify({}) });
export const getVersionEntries = (id: number, classId?: number) =>
  apiFetch<EntryRow[]>(`/timetable/versions/${id}/entries${classId ? `?school_class=${classId}` : ''}`);

// Saved section timetables. Saving freezes that section's timetable with a timestamp.
export interface SavedCell { text: string; teacher: number | null }
export interface SectionSave { id: number; school_class: number; label: string; created_at: string; cells: Record<string, SavedCell> }
export const getSectionTimetables = (classId: number) =>
  apiFetch<SectionSave[]>(`/timetable/sections?school_class=${classId}`);
export const saveSectionTimetable = (classId: number, cells: Record<string, SavedCell>, label: string) =>
  apiFetch<SectionSave>('/timetable/sections', { method: 'POST', body: JSON.stringify({ school_class: classId, cells, label }) });

// Rename a saved version. Its name is what the admin list, the view and the workload show.
export const renameVersion = (id: number, label: string) =>
  apiFetch<VersionRow>(`/timetable/versions/${id}/rename`, { method: 'POST', body: JSON.stringify({ label }) });

// One period of the whole-college timetable, as allocated in the generator. Rooms are assigned by the server.
export interface PublishEntry { school_class: number; subject: number; teacher: number; day_of_week: string; period_number: number }
// The generator's grid for one class: its slots (with times, washroom and lunch columns) and the cell text, keyed "Mon|classId|P1".
export interface GridSlot { key: string; label: string; start: string; end: string; kind: 'class' | 'washroom' | 'lunch' | 'break' }
export interface GridClass { slots: GridSlot[]; sat_slots?: GridSlot[]; cells: Record<string, string> }
export const getVersionGrid = (id: number) => apiFetch<Record<string, GridClass>>(`/timetable/versions/${id}/grid`);
// Save the allocated timetable as a new version. It becomes the live timetable and is frozen.
export const publishTimetable = (label: string, entries: PublishEntry[], grid: Record<string, GridClass>) =>
  apiFetch<VersionRow>('/timetable/publish', { method: 'POST', body: JSON.stringify({ label, entries, grid }) });
