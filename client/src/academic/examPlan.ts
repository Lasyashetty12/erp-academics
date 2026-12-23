import { activeSiteId, loadSites } from './sites';
import { SLOTS, Staff, WEEKDAYS, allSections, getStaff, getStudents, getTimetables, timetableRows } from './sampleData';
import { apiFetch } from '../services/api';
import { loadClassroomsFor } from './classrooms';
import { buildSeating } from './seating';
import { examSave, onExamState } from './workspace';

// The current exam plan, as saved on the server (GET /api/exam-workspace/state fills it).
export type Syllabus = '1st' | '2nd'; // the paper LT (repeater) classes write; 11th and 12th follow their own class
/** A question paper saved in the Question Paper Generator that is written in this exam, with the classes that write it. */
export interface ExamPaper { id: string; name: string; durationMin: number; sectionIds: string[] }
export interface SavedPaper { id: string; name: string; exam_label: string; klass: string; duration_min: number; question_count: number; date: string | null }
export const fetchSavedPapers = () => apiFetch<SavedPaper[]>('/qpaper/papers/');
export interface ExamPlan {
  name: string; date: string; start: string; durationMin: number;
  campus?: string; /* site id where the exam is conducted */ syllabus: Syllabus; /* LT paper */ pattern?: 'zigzag' | 'ushape'; sectionIds: string[]; papers?: ExamPaper[]; roomIds: string[]; demand: Record<string, number>; // demand = faculty wanted from each department
}
export const sectionsFor = () => allSections();
const KEY = 'mt-exam-plan';
// Old saved plans may miss fields; fill them in so a screen never crashes on them.
export const fixPlan = (p: any): ExamPlan => ({
  name: typeof p?.name === 'string' ? p.name : 'Exam', date: typeof p?.date === 'string' ? p.date : todayIso(),
  start: typeof p?.start === 'string' ? p.start : '09:00', durationMin: Number(p?.durationMin) || 180,
  campus: typeof p?.campus === 'string' && loadSites().some((x) => x.id === p.campus) ? p.campus : activeSiteId(),
  syllabus: p?.syllabus === '1st' ? '1st' : '2nd',
  pattern: p?.pattern === 'ushape' ? 'ushape' : 'zigzag', sectionIds: Array.isArray(p?.sectionIds) ? p.sectionIds : [], roomIds: Array.isArray(p?.roomIds) ? p.roomIds : [],
  demand: p?.demand && typeof p.demand === 'object' ? p.demand : {},
  papers: Array.isArray(p?.papers) ? p.papers.filter((x: any) => x && typeof x.id === 'string').map((x: any) => ({ id: x.id, name: String(x.name || 'Paper'), durationMin: Number(x.durationMin) || 180, sectionIds: Array.isArray(x.sectionIds) ? x.sectionIds.map(String) : [] })) : [],
});
let cached: ExamPlan | null = null;
let attendance: Record<string, 'present' | 'absent' | 'leave'> = {};
onExamState((s) => { cached = s.plan ? fixPlan(s.plan) : null; attendance = s.attendance || {}; });
void KEY;
export const loadPlan = (): ExamPlan | null => cached;
/** Students marked by the invigilators (My exam duties) for the current exam, by student id. */
export const examAttendance = () => attendance;
// The seats are worked out here with the same rules the screen draws, and saved with the plan, so students
// (Exam seating) and invigilators (My exam duties) see exactly the seat shown on Set up exam.
const seatsOf = (p: ExamPlan) => {
  const rooms = loadClassroomsFor(p.campus || '').filter((r) => p.roomIds.includes(r.id)); // Blueprint order, as the screen seats them
  const secs = allSections().filter((s) => p.sectionIds.includes(s.id));
  return buildSeating(rooms, secs, getStudents, p.syllabus, p.pattern).plans.flatMap((rp) => rp.seats.filter((s) => s.student).map((s) => ({
    studentId: s.student!.id, roomId: rp.room.id, bench: s.bench + 1, seat: s.side + 1, label: s.label, group: s.group,
  })));
};
export const savePlan = (p: ExamPlan) => {
  cached = fixPlan(p);
  const plan = cached; const seats = seatsOf(plan);
  examSave(() => apiFetch('/exam-workspace/plan', { method: 'PUT', body: JSON.stringify({ plan, seats }) }));
};
export const clearPlan = () => { cached = null; examSave(() => apiFetch('/exam-workspace/plan', { method: 'DELETE' })); };

export const todayIso = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
export const toMin = (t: string) => { // "08:30 AM" or "13:05"
  const m = /^(\d{1,2}):(\d{2})\s*(AM|PM)?$/i.exec(t.trim()); if (!m) return 0;
  let h = +m[1]; const ap = m[3]?.toUpperCase(); if (ap === 'PM' && h < 12) h += 12; if (ap === 'AM' && h === 12) h = 0; return h * 60 + +m[2];
};
export const fmtTime = (t: string) => { const m = toMin(t); const h = Math.floor(m / 60); return `${String(h % 12 || 12).padStart(2, '0')}:${String(m % 60).padStart(2, '0')} ${h >= 12 ? 'PM' : 'AM'}`; };
export const planStart = (p: ExamPlan) => new Date(`${p.date}T${p.start}:00`);

export const isTeacher = (s: Staff) => s.role !== 'Non-Teaching' && s.subject !== 'Administration';

// Faculty who have no lecture during the exam hours (lectures of the exam classes themselves are cancelled)
export const freeFaculty = (date: string, start: string, durationMin: number, examSections: string[], taken: string[] = []): Staff[] => {
  const day = new Date(`${date}T00:00:00`).getDay(); const d = (day + 6) % 7; // Mon = 0
  const from = toMin(start), to = from + durationMin; const busy = new Set<string>();
  const rows = timetableRows();
  if (rows.length) {
    // the live timetable from the server, with each period's real times (the server checks the same rule)
    rows.forEach((r) => { if (r.day === d && !examSections.includes(r.sectionId) && r.start && r.end && toMin(r.start) < to && toMin(r.end) > from) busy.add(r.staffId); });
  } else if (d < WEEKDAYS.length) {
    const classSlots = SLOTS.filter((s) => s.kind === 'class');
    getTimetables().forEach((grid, sid) => {
      if (examSections.includes(sid)) return;
      grid[d].forEach((cell, p) => { const sl = classSlots[p]; if (sl && toMin(sl.start) < to && toMin(sl.end) > from) busy.add(cell.staffId); });
    });
  }
  return getStaff().filter((s) => isTeacher(s) && !busy.has(s.id) && !taken.includes(s.id));
};

export const sectionsAll = () => allSections();
