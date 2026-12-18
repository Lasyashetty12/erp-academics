import { apiFetch } from '../services/api';
import { showToast } from '../utils/toast';
import { fetchCampuses, setCampuses } from './campuses';
import { hydrateAcademics, isHydrated, type SectionDef, type Staff, type Student, type TimetableRow } from './sampleData';

// The older in-browser screens (Exam Management, Hostel, Gate pass, Blueprint) keep their data in small
// modules (sampleData, examPlan, notify, outpass). CampusGate fills those modules from the server before
// such a screen opens, and every change they make is sent back here, one request after another.

export interface ExamState {
  me: { role: string; staffId: string | null; department: string | null };
  plan: any | null;
  requests: any[];
  notes: any[];
  attendance: Record<string, 'present' | 'absent' | 'leave'>;
}

type ExamHydrator = (s: ExamState) => void;
type OutpassHydrator = (list: any[]) => void;
let examHydrator: ExamHydrator | null = null;
let outpassHydrator: OutpassHydrator | null = null;
export const onExamState = (f: ExamHydrator) => { examHydrator = f; };
export const onOutpasses = (f: OutpassHydrator) => { outpassHydrator = f; };

const EXAM_ROLES = ['ADMIN', 'PRINCIPAL', 'EXAM_DEPARTMENT', 'HOD', 'TEACHER'];
const OUTPASS_ROLES = ['ADMIN', 'PRINCIPAL', 'WARDEN', 'HEAD_WARDEN', 'GATE_STAFF'];
const STAFF_ROLES = [...EXAM_ROLES, 'STAFF', 'NON_TEACHING_STAFF', 'WARDEN', 'HEAD_WARDEN', 'GATE_STAFF', 'FLOOR_ATTENDER'];

export const loadExamState = async () => {
  const s = await apiFetch<ExamState>('/exam-workspace/state');
  examHydrator?.(s);
  return s;
};

/** Everything the screens behind CampusGate read. Only the Blueprint is required; the rest fills in when allowed. */
export async function loadWorkspace(branchId: string, role: string): Promise<void> {
  const [campuses, academics, exam, outpasses] = await Promise.all([
    fetchCampuses(branchId),
    STAFF_ROLES.includes(role)
      ? apiFetch<{ staff: Staff[]; sections: SectionDef[]; students: Student[]; timetable: TimetableRow[] }>('/workspace/academics').catch(() => null)
      : Promise.resolve(null),
    EXAM_ROLES.includes(role) ? apiFetch<ExamState>('/exam-workspace/state').catch(() => null) : Promise.resolve(null),
    OUTPASS_ROLES.includes(role) ? apiFetch<{ outpasses: any[] }>('/gate-pass/outpasses').catch(() => null) : Promise.resolve(null),
  ]);
  if (academics) hydrateAcademics(academics);
  setCampuses(campuses);
  if (exam) examHydrator?.(exam);
  if (outpasses) outpassHydrator?.(outpasses.outpasses);
}

// ---------- saving: changes go to the server in the order they were made ----------
let chain: Promise<unknown> = Promise.resolve();
let pending = 0;
const listeners = new Set<() => void>();
/** Called after the server has the changes (or refused one), so a screen can redraw from what it saved. */
export const onSynced = (f: () => void) => { listeners.add(f); return () => { listeners.delete(f); }; };

export function enqueue(task: () => Promise<unknown>, after?: () => Promise<unknown>) {
  pending++;
  chain = chain
    .then(task)
    .catch((e: any) => { showToast(e?.message || 'Could not save. Showing what the server has.', 'error'); })
    .then(async () => {
      pending--;
      if (pending === 0) {
        try { await (after ? after() : Promise.resolve()); } catch { /* the next open loads again */ }
        listeners.forEach((f) => f());
      }
    });
  return chain;
}
export const examSave = (task: () => Promise<unknown>) => enqueue(task, loadExamState);

/** Saves the beds chosen by the hostel shuffle (only when the hostel came from the server). */
export const saveHostelPlacements = (students: Student[]) => {
  const placements = students.filter((s) => s.hostel?.roomId && typeof s.hostel.position === 'number')
    .map((s) => ({ student_id: s.id, room_id: s.hostel!.roomId, position: s.hostel!.position }));
  if (!isHydrated() || !placements.length) return;
  enqueue(() => apiFetch('/hostel/placements', { method: 'POST', body: JSON.stringify({ placements }) }), reloadAcademics);
};
const reloadAcademics = async () => {
  hydrateAcademics(await apiFetch('/workspace/academics'));
};
