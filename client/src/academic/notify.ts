import { SubjectName } from './sampleData';
import { apiFetch } from '../services/api';
import { examSave, onExamState } from './workspace';

// Invigilation requests and notifications, saved on the server (GET /api/exam-workspace/state fills them).
// One request per department: Exam Management says how many faculty it needs, the HOD picks them.
export interface DutyRequest {
  id: string; examName: string; date: string; start: string; durationMin: number; sectionIds: string[];
  dept: SubjectName; count: number; roomIds: string[]; roomNames: string[];   // one room for each faculty wanted
  status: 'pending' | 'assigned'; staffIds: string[]; createdAt: number; assignedAt?: number;
}
export interface Note { id: string; to: 'exam' | 'hod' | 'staff'; dept?: SubjectName; staffId?: string; reqId?: string; roomId?: string; text: string; ts: number; read: boolean }

let requests: DutyRequest[] = [];
let notes: Note[] = [];
onExamState((s) => { requests = (s.requests || []) as DutyRequest[]; notes = (s.notes || []).map((n: any) => ({ ...n, dept: n.dept ?? undefined, staffId: n.staffId ?? undefined, reqId: n.reqId ?? undefined, roomId: n.roomId ?? undefined })); });

export const loadRequests = () => requests.filter((r) => r && typeof r === 'object').map((r) => ({ ...r, sectionIds: r.sectionIds || [], roomIds: r.roomIds || [], roomNames: r.roomNames || [], staffIds: r.staffIds || [], count: Number(r.count) || 0 }));
export const saveRequests = (l: DutyRequest[]) => {
  const before = new Map(requests.map((r) => [r.id, r]));
  requests = l;
  // A HOD assigning faculty: the server checks each one is free in the live timetable.
  const assigned = l.filter((r) => r.status === 'assigned' && before.get(r.id)?.status === 'pending');
  if (assigned.length) {
    assigned.forEach((r) => examSave(() => apiFetch(`/exam-workspace/requests/${r.id.replace(/^rq/, '')}/assign`, { method: 'POST', body: JSON.stringify({ staffIds: r.staffIds }) })));
    return;
  }
  examSave(() => apiFetch('/exam-workspace/requests', { method: 'PUT', body: JSON.stringify({ requests: l.map((r) => ({ dept: r.dept, roomIds: r.roomIds })) }) }));
};
export const loadNotes = () => [...notes].sort((a, b) => b.ts - a.ts);
export const addNotes = (n: Omit<Note, 'id' | 'ts' | 'read'>[]) => {
  const now = Date.now();
  notes = [...notes, ...n.map((x, i) => ({ ...x, id: `n${now}-${i}`, ts: now + i, read: false }))];
  examSave(() => apiFetch('/exam-workspace/notes', { method: 'POST', body: JSON.stringify({ notes: n }) }));
};
export const markNotesRead = (ids: string[]) => {
  notes = notes.map((n) => (ids.includes(n.id) ? { ...n, read: true } : n));
  const saved = ids.filter((id) => /^n\d+$/.test(id));
  if (saved.length) examSave(() => apiFetch('/exam-workspace/notes/read', { method: 'POST', body: JSON.stringify({ ids: saved }) }));
};
