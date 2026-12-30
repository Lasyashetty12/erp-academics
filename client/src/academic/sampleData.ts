import { useEffect, useState } from 'react';
// Sample data for the academic flow (Students / Classes / Staffs).
// Everything is generated deterministically so screens look the same on every
// load. Swap these functions for API calls when the database is connected.

export type Status = 'P' | 'A' | 'L' | 'H';
export type SubjectName =
  | 'Physics' | 'Chemistry' | 'Mathematics' | 'Biology' | 'Computer Science'
  | 'English' | 'Kannada' | 'Hindi' | 'Sanskrit' | 'Administration';

// The app starts empty. Everything below is kept in this browser's storage and edited with the Add screens.
interface Store { staff: Staff[]; sections: SectionDef[]; students: Student[] }
const STORE_KEY = 'erp-store-v1';
// Nothing is kept in the browser: the lists come from the server and an old copy left by an earlier version is dropped.
const loadStore = (): Store => {
  try { localStorage.removeItem(STORE_KEY); } catch { /* storage blocked */ }
  return { staff: [], sections: [], students: [] };
};
const store: Store = loadStore();
const listeners = new Set<() => void>();
export const useStoreVersion = () => { const [, set] = useState(0); useEffect(() => { const f = () => set((n) => n + 1); listeners.add(f); return () => { listeners.delete(f); }; }, []); };
const persist = () => { listeners.forEach((f) => f()); stdCache = null; ttCache = null; };

// ---------- helpers ----------
const hash = (s: string) => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
};
const rng = (seed: string) => {
  let a = hash(seed) || 1;
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};
const pick = <T,>(r: () => number, arr: T[]) => arr[Math.floor(r() * arr.length)];
export const pct = (a: number, b: number) => (b ? Math.round((a / b) * 100) : 0);
export const ordinal = (n: number) => {
  const s = ['th', 'st', 'nd', 'rd']; const v = n % 100;
  return n + (s[(v - 20) % 10] || s[v] || s[0]);
};

const FIRST_M = ['Adithya', 'Rahul', 'Karthik', 'Manoj', 'Pranav', 'Harsha', 'Naveen', 'Sachin', 'Darshan', 'Varun', 'Chetan', 'Mohith', 'Yashwanth', 'Sumanth', 'Abhishek', 'Rohan', 'Tejas', 'Nikhil', 'Vinay', 'Shreyas', 'Ganesh', 'Lokesh', 'Bharath', 'Kishan', 'Suhas'];
const FIRST_F = ['Ananya', 'Divya', 'Meghana', 'Pooja', 'Shreya', 'Keerthi', 'Nandini', 'Sneha', 'Bhavana', 'Chaitra', 'Deepika', 'Harshitha', 'Kavya', 'Lakshmi', 'Namratha', 'Rakshitha', 'Sahana', 'Tejaswini', 'Vaishnavi', 'Spoorthi'];
const LAST = ['S', 'N', 'R', 'K', 'M', 'G', 'B', 'H', 'P', 'V', 'Gowda', 'Naik', 'Shetty', 'Hegde', 'Patil', 'Reddy', 'Bhat', 'Rao'];

// ---------- structure: standard > class (stream) > batch > section ----------
export interface SectionDef {
  id: string; std: string; stream: string; batch: string; code: string;
  title: string;            // "12th - PCMB - FTB"
  subjects: SubjectName[];
  classTeacherId: string;
  count: number;
}
export interface BatchDef { name: string; sections: SectionDef[] }
export interface StreamDef { stream: string; label: string; subjects: SubjectName[]; batches: BatchDef[] }
export interface StandardDef { id: string; label: string; full: string; streams: StreamDef[] }

export const PCMB: SubjectName[] = ['Physics', 'Chemistry', 'Mathematics', 'Biology'];
export const PCMC: SubjectName[] = ['Physics', 'Chemistry', 'Mathematics', 'Computer Science'];

// ---------- staff ----------
export interface Staff {
  id: string; name: string; gender: 'Male' | 'Female'; role: 'HOD' | 'Teacher' | 'Non-Teaching';
  designation: string; subject: SubjectName; mobile: string; email: string; empId: string;
  qualification: string; experience: number; region: string; joined: string;
  department?: string; // the department's name as the server holds it
}
export const TEACHING_SUBJECTS: SubjectName[] = ['Physics', 'Chemistry', 'Mathematics', 'Biology', 'Computer Science', 'English', 'Kannada', 'Hindi', 'Sanskrit'];
export const ALL_DEPTS: SubjectName[] = [...TEACHING_SUBJECTS, 'Administration'];

const TEACHER_COUNT: Record<string, number> = { Physics: 5, Chemistry: 5, Mathematics: 5, Biology: 4, 'Computer Science': 3, English: 3, Kannada: 2, Hindi: 2, Sanskrit: 2, Administration: 0 };
const NT_ROLES: Record<string, string[]> = {
  Physics: ['Physics Lab Assistant'], Chemistry: ['Chemistry Lab Assistant', 'Lab Attender'], Mathematics: ['Department Assistant'],
  Biology: ['Biology Lab Assistant', 'Lab Attender'], 'Computer Science': ['Computer Lab Technician'], English: ['Department Assistant'],
  Kannada: [], Hindi: [], Sanskrit: [],
  Administration: ['Office Superintendent', 'Accountant', 'Admissions Clerk', 'Librarian', 'Front Office Executive', 'Floor Attender', 'Gate Keeper'],
};
const QUAL: Record<string, string> = { Physics: 'M.Sc Physics, B.Ed', Chemistry: 'M.Sc Chemistry, B.Ed', Mathematics: 'M.Sc Mathematics, B.Ed', Biology: 'M.Sc Zoology, B.Ed', 'Computer Science': 'MCA, B.Ed', English: 'M.A English, B.Ed', Kannada: 'M.A Kannada, B.Ed', Hindi: 'M.A Hindi, B.Ed', Sanskrit: 'M.A Sanskrit, B.Ed', Administration: 'B.Com / MBA' };

export const getStaff = (): Staff[] => store.staff;
export interface NewStaff { name: string; gender: 'Male' | 'Female'; role: Staff['role']; designation: string; subject: SubjectName; mobile: string; email: string; empId: string; qualification: string; experience: number; region: string; joined: string }
export const addStaff = (n: NewStaff): Staff => {
  const id = `stf-${Date.now().toString(36)}${Math.floor(Math.random() * 1296).toString(36)}`;
  const st: Staff = { id, ...n, empId: n.empId || `EMP${1000 + store.staff.length + 1}` };
  if (st.role === 'HOD') store.staff.forEach((x) => { if (x.subject === st.subject && x.role === 'HOD') x.role = 'Teacher'; });
  store.staff.push(st); persist(); return st;
};
const UNASSIGNED: Staff = { id: '', name: 'Not assigned', gender: 'Male', role: 'Teacher', designation: '', subject: 'Administration', mobile: '', email: '', empId: '', qualification: '', experience: 0, region: '', joined: '' };
// Each demo login is one real person from the staff list, so names and requests stay consistent everywhere.
export const accountStaff = (_email?: string, _role?: string): Staff | null => null;
export const staffOf = (dept: SubjectName) => {
  const all = getStaff().filter((s) => s.subject === dept);
  return {
    hod: all.find((s) => s.role === 'HOD') || null,
    teaching: all.filter((s) => s.role === 'Teacher'),
    nonTeaching: all.filter((s) => s.role === 'Non-Teaching'),
  };
};

// ---------- sections ----------
let stdCache: StandardDef[] | null = null;
const STD_INFO: { id: string; label: string; full: string }[] = [
  { id: '11', label: '11th', full: '11th - Standard' }, { id: '12', label: '12th', full: '12th - Standard' }, { id: 'LT', label: 'LT', full: 'LT - Long Term' },
];
export const STREAM_LABEL: Record<string, string> = { PCMB: 'Physics, Chemistry, Maths, Biology', PCMC: 'Physics, Chemistry, Maths, Computer Science' };
export const getStandards = (): StandardDef[] => {
  if (stdCache) return stdCache;
  stdCache = STD_INFO.map((p) => {
    const secs = store.sections.filter((x) => x.std === p.id).map((x) => ({ ...x, count: store.students.filter((st) => st.sectionId === x.id).length }));
    const streams: StreamDef[] = [];
    secs.forEach((sec) => {
      let st = streams.find((x) => x.stream === sec.stream);
      if (!st) { st = { stream: sec.stream, label: STREAM_LABEL[sec.stream] || sec.stream, subjects: sec.subjects, batches: [] }; streams.push(st); }
      let b = st.batches.find((x) => x.name === sec.batch);
      if (!b) { b = { name: sec.batch, sections: [] }; st.batches.push(b); }
      b.sections.push(sec);
    });
    return { ...p, streams };
  });
  return stdCache;
};
export interface NewSection { std: string; stream: string; batch: string; code: string; classTeacherId?: string }
export const addSection = (n: NewSection): SectionDef | string => {
  const code = n.code.trim().toUpperCase(); const batch = n.batch.trim();
  if (!code || !batch) return 'Enter a batch and a section name.';
  const id = `${n.std}-${n.stream}-${code}`;
  if (store.sections.some((x) => x.id === id)) return `Section ${code} already exists in ${n.std} - ${n.stream}.`;
  const label = STD_INFO.find((x) => x.id === n.std)?.label || n.std;
  const sec: SectionDef = { id, std: n.std, stream: n.stream, batch, code, title: `${label} - ${n.stream} - ${code}`, subjects: n.stream === 'PCMB' ? PCMB : PCMC, classTeacherId: n.classTeacherId || '', count: 0 };
  store.sections.push(sec); persist(); return sec;
};
export const allSections = (): SectionDef[] => getStandards().flatMap((s) => s.streams.flatMap((st) => st.batches.flatMap((b) => b.sections)));
export const sectionById = (id: string) => allSections().find((s) => s.id === id) || null;
export const staffById = (id: string): Staff => getStaff().find((s) => s.id === id) || UNASSIGNED;
export const standardTotals = (std: StandardDef) => {
  const secs = std.streams.flatMap((st) => st.batches.flatMap((b) => b.sections));
  return { classes: secs.length, students: secs.reduce((a, s) => a + s.count, 0) };
};

// ---------- students ----------
export interface DocItem { name: string; status: 'Verified' | 'Pending' | 'Missing'; size: string; updated: string }
export interface Student {
  id: string; sectionId: string; no: number; name: string; roll: string; gender: 'Male' | 'Female';
  sslc: string; hostel: null | { block: string; floor: string; room: string; bed: string; campusId?: string; roomId?: string; position?: number };
  warden: null | { name: string; phone: string };
  fatherName: string; fatherOccupation: string; phone: string; dob: string; blood: string; active: boolean; boarder: boolean; parentUser?: string;
  deact: null | { reason: string; staff: string; date: string };
  ability: number; docs: DocItem[];
}
const SSLC = ['ICSE', 'CBSE', 'State', 'State', 'CBSE'];
const OCC = ['Farmer', 'Business', 'Government Employee', 'Teacher', 'Engineer', 'Doctor', 'Driver', 'Shopkeeper', 'Bank Employee'];
export const WARDENS = [{ name: 'Mr. Basavaraj K', phone: '9448012345' }, { name: 'Mrs. Shobha R', phone: '9886023456' }, { name: 'Mr. Manjunath G', phone: '9845034567' }];

export const getStudents = (sectionId: string): Student[] => store.students.filter((x) => x.sectionId === sectionId).sort((a, b) => a.no - b.no);
export interface NewStudent { sectionId: string; name: string; roll: string; gender: 'Male' | 'Female'; dob: string; blood: string; sslc: string; fatherName: string; fatherOccupation: string; phone: string; boarder: boolean }
export const addStudent = (n: NewStudent): Student => {
  const mine = store.students.filter((x) => x.sectionId === n.sectionId);
  const no = (mine.reduce((m, x) => Math.max(m, x.no), 0)) + 1;
  const d = (name: string): DocItem => ({ name, status: 'Missing', size: '-', updated: '-' });
  const st: Student = {
    id: `${n.sectionId}-${no}`, sectionId: n.sectionId, no, name: n.name, roll: n.roll || String(no), gender: n.gender, sslc: n.sslc, hostel: null, warden: null,
    fatherName: n.fatherName, fatherOccupation: n.fatherOccupation, phone: n.phone, dob: n.dob, blood: n.blood, active: true, boarder: n.boarder, deact: null, ability: 0.5,
    docs: [d('SSLC Marks Card'), d('Aadhaar Card'), d('Transfer Certificate'), d('Caste / Income Certificate'), d('Passport Photo'), d('Hostel Agreement')],
  };
  store.students.push(st); persist(); return st;
};
export const findStudent = (id: string): Student | null => store.students.find((s) => s.id === id) || null;
export const standardStudents = (stdId: string) => allSections().filter((s) => s.std === stdId).flatMap((s) => getStudents(s.id));

// ---------- tests ----------
export interface QResult { n: number; subject: SubjectName; chapter: string; status: 'correct' | 'wrong' | 'skipped'; marked: string; key: string; secs: number; text?: string; opts?: { l: string; text: string }[]; concept?: string; images?: string[]; optionImages?: string[][]; solution?: string; solutionImages?: string[] }
export interface SubjectResult { subject: SubjectName; total: number; correct: number; wrong: number; skipped: number; marks: number; max: number; mins: number }
export interface TestResult {
  id: string; name: string; date: string; kind: string; group: string; marks: number; max: number; percent: number; rank: number; classSize: number;
  percentile: number; correct: number; wrong: number; skipped: number; accuracy: number; mins: number; subjects: SubjectResult[]; questions: QResult[];
  classAvg?: number; topper?: number; // percent, only for real tests
}
export const CHAPTERS: Record<string, string[]> = {
  Physics: ['Kinematics', 'Laws of Motion', 'Work Energy Power', 'Rotational Motion', 'Gravitation', 'Thermodynamics', 'Electrostatics', 'Current Electricity'],
  Chemistry: ['Mole Concept', 'Atomic Structure', 'Chemical Bonding', 'Equilibrium', 'Thermodynamics', 'Organic Basics', 'Hydrocarbons', 'Electrochemistry'],
  Mathematics: ['Sets & Relations', 'Trigonometry', 'Complex Numbers', 'Sequences', 'Limits', 'Derivatives', 'Integrals', 'Probability'],
  Biology: ['Cell Biology', 'Plant Kingdom', 'Animal Kingdom', 'Genetics', 'Human Physiology', 'Ecology', 'Biotechnology', 'Evolution'],
  'Computer Science': ['Number Systems', 'Python Basics', 'Data Structures', 'Boolean Logic', 'Networking', 'Databases', 'Algorithms', 'Web Basics'],
};
const TESTS = [
  ['Unit Test 1', 'Unit', '2026-06-20'], ['Weekly Test 2', 'Weekly', '2026-07-04'], ['Unit Test 2', 'Unit', '2026-07-25'], ['Weekly Test 4', 'Weekly', '2026-08-08'],
  ['Part Test 1', 'Part', '2026-08-22'], ['Weekly Test 6', 'Weekly', '2026-09-05'], ['Grand Test 1', 'Grand', '2026-09-19'], ['Part Test 2', 'Part', '2026-10-03'],
  ['Weekly Test 8', 'Weekly', '2026-10-10'], ['Grand Test 2', 'Grand', '2026-10-17'], ['Unit Test 3', 'Unit', '2026-10-24'], ['Grand Test 3', 'Grand', '2026-10-31'],
];
type TestDef = [name: string, kind: string, date: string, group: string];
export type ExamFamily = 'NEET' | 'JEE' | 'KCET';
export const EXAM_FAMILIES: ExamFamily[] = ['NEET', 'JEE', 'KCET'];
export const examFamily = (sec: SectionDef): '' | ExamFamily => (/NEET/i.test(sec.batch) ? 'NEET' : /JEE/i.test(sec.batch) ? 'JEE' : /KCET/i.test(sec.batch) ? 'KCET' : '');
// NEET has no Maths, JEE has no Biology, KCET covers all four.
export const FAMILY_SUBJECTS: Record<ExamFamily, SubjectName[]> = {
  NEET: ['Physics', 'Chemistry', 'Biology'], JEE: ['Physics', 'Chemistry', 'Mathematics'], KCET: ['Physics', 'Chemistry', 'Mathematics', 'Biology'],
};
export const subjectsForGroup = (sec: SectionDef, group: string): SubjectName[] => FAMILY_SUBJECTS[group as ExamFamily] ?? sec.subjects;
const PU1_TESTS: [string, string][] = [['1st PU Syllabus Test 1', '2026-07-11'], ['1st PU Syllabus Test 2', '2026-08-15'], ['1st PU Syllabus Test 3', '2026-09-12']];
const MOCK_DATES: Record<ExamFamily, [string, string]> = { NEET: ['2026-09-26', '2026-10-31'], JEE: ['2026-10-03', '2026-11-07'], KCET: ['2026-10-10', '2026-11-14'] };
const testCache = new Map<string, TestDef[]>();
// Everyone writes the regular tests of their own class and the NEET, JEE and KCET mock tests. 2nd PU and LT students also write 1st PU syllabus tests.
export const testsFor = (_sec: SectionDef): TestDef[] => [];
export const _unusedTestsFor = (sec: SectionDef): TestDef[] => {
  const hit = testCache.get(sec.id); if (hit) return hit;
  const own = sec.std === '11' ? '1st PU syllabus' : sec.std === '12' ? '2nd PU syllabus' : 'LT syllabus';
  const list: TestDef[] = TESTS.map(([n, k, d]) => [n, k, d, own]);
  if (sec.std !== '11') PU1_TESTS.forEach(([n, d]) => list.push([n, 'Syllabus', d, '1st PU syllabus']));
  EXAM_FAMILIES.forEach((fam) => MOCK_DATES[fam].forEach((d, i) => list.push([`${fam} Mock Test ${i + 1}`, 'Mock', d, fam])));
  list.sort((a, b) => (a[2] < b[2] ? -1 : a[2] > b[2] ? 1 : 0));
  testCache.set(sec.id, list); return list;
};

const QPS = 25;

const resCache = new Map<string, Map<string, TestResult[]>>();
export const sectionResults = (sectionId: string): Map<string, TestResult[]> => {
  const live = realSec.get(sectionId); if (live) return live;
  const hit = resCache.get(sectionId); if (hit) return hit;
  const sec = sectionById(sectionId)!; const studs = getStudents(sectionId);
  const map = new Map<string, TestResult[]>();
  studs.forEach((st) => {
    if (!sec || !testsFor(sec).length) { map.set(st.id, []); return; }
    const rows: TestResult[] = testsFor(sec).map(([name, kind, date, group], ti) => {
      const trend = 1 + (ti - 6) * 0.008;
      // The same draws give the totals now and the question-by-question list later, so the long
      // list is only built when a screen actually opens it (the leaderboard never does).
      const draw = (collect: boolean) => {
        const r = rng(`res-${st.id}-${ti}`);
        const questions: QResult[] = [];
        const subjects: SubjectResult[] = subjectsForGroup(sec, group).map((sub) => {
          let correct = 0, wrong = 0, skipped = 0, mins = 0;
          const subAbility = Math.min(0.97, Math.max(0.12, st.ability * trend + (hash(st.id + sub) % 21 - 10) / 100));
          for (let q = 0; q < QPS; q++) {
            const diff = r() * 0.6; const x = r();
            const pc = subAbility * (1 - diff * 0.35);
            const key = 'ABCD'[Math.floor(r() * 4)];
            let status: QResult['status']; let marked = '-';
            if (x < pc) { status = 'correct'; marked = key; correct++; }
            else if (x < pc + (1 - pc) * 0.62) { status = 'wrong'; marked = 'ABCD'.replace(key, '')[Math.floor(r() * 3)]; wrong++; }
            else { status = 'skipped'; skipped++; }
            const secs = 25 + Math.floor(r() * 110); mins += secs / 60;
            if (collect) questions.push({ n: questions.length + 1, subject: sub, chapter: CHAPTERS[sub][(q + ti) % 8], status, marked, key, secs });
          }
          return { subject: sub, total: QPS, correct, wrong, skipped, marks: correct * 4 - wrong, max: QPS * 4, mins: Math.round(mins) };
        });
        return { subjects, questions };
      };
      const { subjects } = draw(false);
      const marks = subjects.reduce((a, s) => a + s.marks, 0); const max = QPS * 4 * subjects.length;
      const correct = subjects.reduce((a, s) => a + s.correct, 0); const wrong = subjects.reduce((a, s) => a + s.wrong, 0);
      const row = {
        id: `${st.id}-t${ti + 1}`, name, kind, group, date, marks, max, percent: Math.max(0, Math.round((marks / max) * 100)), rank: 0, classSize: studs.length, percentile: 0,
        correct, wrong, skipped: QPS * subjects.length - correct - wrong, accuracy: pct(correct, correct + wrong), mins: subjects.reduce((a, s) => a + s.mins, 0), subjects,
      } as TestResult;
      let qs: QResult[] | null = null;
      Object.defineProperty(row, 'questions', { enumerable: true, get: () => (qs ??= draw(true).questions) });
      return row;
    });
    map.set(st.id, rows);
  });
  testsFor(sec).forEach((_, ti) => {
    const order = studs.map((s) => ({ id: s.id, m: map.get(s.id)![ti]?.marks ?? 0 })).sort((a, b) => b.m - a.m);
    order.forEach((o, idx) => { const t = map.get(o.id)![ti]; t.rank = idx + 1; t.percentile = Math.round(((studs.length - idx - 1) / Math.max(1, studs.length - 1)) * 1000) / 10; });
  });
  resCache.set(sectionId, map);
  return map;
};
export const studentTests = (st: Student) => sectionResults(st.sectionId).get(st.id) || [];

// ---------- real students: their tests come from the server instead of being drawn here ----------
const realSec = new Map<string, Map<string, TestResult[]>>();
export const isReal = (st: Student) => realSec.get(st.sectionId)?.has(st.id) ?? false;
export interface ApiAnalysisTest {
  id: string; name: string; date: string; mode: string; group?: string; marks: number; max: number; rank: number; class_size: number; class_avg: number | null; top: number | null;
  subjects: { subject: string; marks: number; max: number; questions: { n: number; text: string; options: Record<string, string>; key: string; marked: string; status: QResult['status']; marks: number; chapter?: string; concept?: string; secs?: number; images?: string[]; option_images?: string[][]; solution?: string; solution_images?: string[] }[] }[];
}
/** Puts one real student and the tests the server returned in the store (in memory only), so the analysis screens can read them. */
export const loadRealStudent = (sec: SectionDef, st: Student, api: ApiAnalysisTest[]) => {
  const tests: TestResult[] = api.map((t) => {
    let n = 0;
    const questions: QResult[] = t.subjects.flatMap((sub) => sub.questions.map((q) => ({
      n: ++n, subject: sub.subject as SubjectName, chapter: q.chapter || t.name, status: q.status, marked: q.marked, key: q.key, secs: q.secs ?? 0,
      text: q.text, opts: ['A', 'B', 'C', 'D'].map((l) => ({ l, text: q.options[l] ?? '' })),
      concept: q.concept, images: q.images, optionImages: q.option_images, solution: q.solution, solutionImages: q.solution_images,
    })));
    const subjects: SubjectResult[] = t.subjects.map((sub) => {
      const qs = questions.filter((q) => q.subject === (sub.subject as SubjectName));
      const correct = qs.filter((q) => q.status === 'correct').length; const wrong = qs.filter((q) => q.status === 'wrong').length;
      return { subject: sub.subject as SubjectName, total: qs.length, correct, wrong, skipped: qs.length - correct - wrong, marks: sub.marks, max: sub.max, mins: Math.round(qs.reduce((a, q) => a + q.secs, 0) / 60) };
    });
    const correct = subjects.reduce((a, x) => a + x.correct, 0); const wrong = subjects.reduce((a, x) => a + x.wrong, 0);
    const size = Math.max(1, t.class_size);
    return {
      id: t.id, name: t.name, date: t.date, kind: t.mode === 'ONLINE' ? 'Online' : 'Offline', group: t.group || 'Class tests', marks: t.marks, max: t.max,
      percent: Math.max(0, pct(t.marks, t.max)), rank: t.rank, classSize: size, percentile: size > 1 ? Math.round(((size - t.rank) / (size - 1)) * 1000) / 10 : 100,
      correct, wrong, skipped: subjects.reduce((a, x) => a + x.skipped, 0), accuracy: pct(correct, correct + wrong), mins: subjects.reduce((a, x) => a + x.mins, 0), subjects, questions,
      classAvg: t.class_avg == null ? undefined : Math.max(0, pct(t.class_avg, t.max)), topper: t.top == null ? undefined : Math.max(0, pct(t.top, t.max)),
    };
  });
  const subjects = [...new Set(tests.flatMap((t) => t.subjects.map((x) => x.subject)))];
  const section = { ...sec, subjects: subjects.length ? subjects : sec.subjects };
  const si = store.sections.findIndex((x) => x.id === section.id); if (si >= 0) store.sections[si] = section; else store.sections.push(section);
  const pi = store.students.findIndex((x) => x.id === st.id); if (pi >= 0) store.students[pi] = st; else store.students.push(st);
  realSec.set(section.id, new Map([[st.id, tests]]));
  resCache.delete(section.id); stdCache = null;
};
/** Class standing for a real student: the average of their ranks in the tests they took. */
export const realStanding = (st: Student) => {
  const t = realSec.get(st.sectionId)?.get(st.id) || [];
  return t.length ? { rank: Math.max(1, Math.round(t.reduce((a, x) => a + x.rank, 0) / t.length)), size: Math.max(...t.map((x) => x.classSize)) } : null;
};
export interface Standing { st: Student; avg: number; tests: number; absents: number; rank: number }
export const leaderboard = (sectionId: string): Standing[] => {
  const res = sectionResults(sectionId);
  const rows = getStudents(sectionId).map((st) => {
    const t = res.get(st.id) || []; const avg = t.length ? Math.round(t.reduce((a, x) => a + x.percent, 0) / t.length) : 0;
    return { st, avg, tests: t.length, absents: 0, rank: 0 };
  }).sort((a, b) => b.avg - a.avg);
  rows.forEach((r, i) => { r.rank = i + 1; });
  return rows;
};
export const sectionTestSummary = (sectionId: string) => {
  const res = sectionResults(sectionId);
  return testsFor(sectionById(sectionId)!).map(([name], ti) => {
    const all = Array.from(res.values()).map((v) => v[ti]);
    const avg = all.length ? Math.round(all.reduce((a, t) => a + t.percent, 0) / all.length) : 0;
    const pass = all.filter((t) => t.percent >= 35).length;
    return { name, avg, appeared: all.length, pass, top: all.length ? Math.max(...all.map((t) => t.percent)) : 0 };
  });
};
export interface ChapterRow { chapter: string; correct: number; wrong: number; skipped: number; total: number; accuracy: number; percent: number; tests: number; avgSecs: number; secs: number }
const chapterOf = (st: Student, subject: SubjectName, group?: string): ChapterRow[] => {
  const tests = studentTests(st).filter((t) => !group || group === 'All tests' || t.group === group);
  const names = isReal(st) ? [...new Set(tests.flatMap((t) => t.questions.filter((q) => q.subject === subject).map((q) => q.chapter)))] : CHAPTERS[subject];
  return names.map((ch) => {
    let c = 0, w = 0, s = 0, secs = 0; const seen = new Set<string>();
    tests.forEach((t) => t.questions.filter((q) => q.subject === subject && q.chapter === ch).forEach((q) => { seen.add(t.id); if (q.status === 'correct') c++; else if (q.status === 'wrong') w++; else s++; secs += q.secs; }));
    const n = c + w + s;
    return { chapter: ch, correct: c, wrong: w, skipped: s, total: n, accuracy: pct(c, c + w), percent: n ? Math.max(0, Math.round(((c * 4 - w) / (n * 4)) * 10000) / 100) : 0, tests: seen.size, avgSecs: n ? Math.round(secs / n) : 0, secs };
  });
};
export const chapterReport = (st: Student, subject: SubjectName, group?: string) => chapterOf(st, subject, group);
export const chapterRanks = (st: Student, subject: SubjectName): Record<string, number> => {
  const out: Record<string, number> = {};
  if (isReal(st)) return out; // the server does not rank chapters
  const all = getStudents(st.sectionId).filter((x) => x.active).map((x) => ({ id: x.id, rows: chapterOf(x, subject) }));
  CHAPTERS[subject].forEach((ch, i) => {
    const sorted = [...all].sort((a, b) => b.rows[i].percent - a.rows[i].percent);
    out[ch] = sorted.findIndex((x) => x.id === st.id) + 1 || sorted.length;
  });
  return out;
};
export interface ChapterTest { test: TestResult; questions: QResult[]; correct: number; wrong: number; skipped: number; marks: number; max: number; secs: number }
export const chapterTests = (st: Student, subject: SubjectName, chapter: string, group?: string): ChapterTest[] =>
  studentTests(st).filter((t) => !group || group === 'All tests' || t.group === group).map((test) => {
    const questions = test.questions.filter((q) => q.subject === subject && q.chapter === chapter);
    const correct = questions.filter((q) => q.status === 'correct').length; const wrong = questions.filter((q) => q.status === 'wrong').length;
    return { test, questions, correct, wrong, skipped: questions.length - correct - wrong, marks: correct * 4 - wrong, max: questions.length * 4, secs: questions.reduce((a, q) => a + q.secs, 0) };
  }).filter((x) => x.questions.length > 0);

// ---------- attendance (students) ----------
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
export const dayName = (d: Date) => DAYS[d.getDay()];
export const fmtDate = (d: Date) => d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
export const sectionAttendance = (sectionId: string, days = 14) => {
  const rows: { sl: number; date: Date; day: string; pct: number; present: number; absent: number; leave: number }[] = [];
  const d = new Date(); let sl = 1;
  while (rows.length < days) {
    if (d.getDay() !== 0) {
      rows.push({ sl: sl++, date: new Date(d), day: dayName(d), pct: 0, present: 0, absent: 0, leave: 0 });
    }
    d.setDate(d.getDate() - 1);
  }
  return rows;
};

// ---------- staff attendance ----------
export const staffStatus = (id: string, d: Date): Status => {
  void id; void d;
  return 'H'; // no attendance has been recorded yet
};
export type Period = 'day' | 'week' | 'month' | 'year';
export interface Bucket { label: string; present: number; absent: number; leave: number; total: number }
export const attendanceSeries = (staff: Staff[], period: Period): Bucket[] => {
  const today = new Date(); const out: Bucket[] = [];
  const count = (d: Date): Bucket => {
    let p = 0, a = 0, l = 0;
    staff.forEach((s) => { const st = staffStatus(s.id, d); if (st === 'P') p++; else if (st === 'A') a++; else if (st === 'L') l++; });
    return { label: '', present: p, absent: a, leave: l, total: staff.length };
  };
  if (period === 'day' || period === 'week') {
    const n = period === 'day' ? 7 : 7;
    for (let i = n - 1; i >= 0; i--) { const d = new Date(today); d.setDate(d.getDate() - i); const b = count(d); b.label = d.getDate() + ' ' + dayName(d); out.push(b); }
  } else if (period === 'month') {
    for (let i = 29; i >= 0; i--) { const d = new Date(today); d.setDate(d.getDate() - i); const b = count(d); b.label = String(d.getDate()); out.push(b); }
  } else {
    for (let m = 11; m >= 0; m--) {
      const first = new Date(today.getFullYear(), today.getMonth() - m, 1); const last = new Date(first.getFullYear(), first.getMonth() + 1, 0);
      let p = 0, a = 0, l = 0, tot = 0;
      for (let dd = 1; dd <= last.getDate(); dd++) {
        const d = new Date(first.getFullYear(), first.getMonth(), dd); if (d > today) break; if (d.getDay() === 0) continue;
        const b = count(d); p += b.present; a += b.absent; l += b.leave; tot += b.total;
      }
      out.push({ label: first.toLocaleDateString('en-GB', { month: 'short' }), present: p, absent: a, leave: l, total: tot });
    }
  }
  return out;
};
export const periodRange = (period: Period): Date[] => {
  const today = new Date(); const n = period === 'day' ? 1 : period === 'week' ? 7 : period === 'month' ? 30 : 365; const out: Date[] = [];
  for (let i = 0; i < n; i++) { const d = new Date(today); d.setDate(d.getDate() - i); if (d.getDay() !== 0 || period === 'day') out.push(d); }
  return out;
};
export const staffPeriodStats = (s: Staff, period: Period) => {
  let p = 0, a = 0, l = 0;
  periodRange(period).forEach((d) => { const st = staffStatus(s.id, d); if (st === 'P') p++; else if (st === 'A') a++; else if (st === 'L') l++; });
  return { present: p, absent: a, leave: l, percent: pct(p, p + a + l) };
};
export const checkIn = (_id: string) => '-';

// ---------- timetable ----------
export interface Slot { key: string; label: string; start: string; end: string; kind: 'class' | 'break' }
export const SLOTS: Slot[] = [
  { key: 'P1', label: 'Period 1', start: '08:30 AM', end: '09:20 AM', kind: 'class' },
  { key: 'P2', label: 'Period 2', start: '09:20 AM', end: '10:10 AM', kind: 'class' },
  { key: 'B1', label: 'Tea Break', start: '10:10 AM', end: '10:30 AM', kind: 'break' },
  { key: 'P3', label: 'Period 3', start: '10:30 AM', end: '11:20 AM', kind: 'class' },
  { key: 'P4', label: 'Period 4', start: '11:20 AM', end: '12:10 PM', kind: 'class' },
  { key: 'B2', label: 'Lunch', start: '12:10 PM', end: '01:00 PM', kind: 'break' },
  { key: 'P5', label: 'Period 5', start: '01:00 PM', end: '01:50 PM', kind: 'class' },
  { key: 'P6', label: 'Period 6', start: '01:50 PM', end: '02:40 PM', kind: 'class' },
  { key: 'P7', label: 'Period 7', start: '02:40 PM', end: '03:30 PM', kind: 'class' },
];
export const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
export interface Cell { subject: SubjectName; staffId: string; room: string; entryId?: number }
let ttCache: Map<string, Cell[][]> | null = null; // sectionId -> [day][classPeriod]
/** One lecture of the live timetable, as the server sends it (day 0 = Monday, real period times). */
export interface TimetableRow { entryId?: number; sectionId: string; day: number; period: number; start: string; end: string; staffId: string; subject: SubjectName; room: string }
let serverRows: TimetableRow[] = [];
let hydrated = false;
let serverHostel = new Map<string, { hostel: Student['hostel']; warden: Student['warden'] }>();
/** The live timetable from the server (empty until CampusGate has loaded it). */
export const timetableRows = (): TimetableRow[] => serverRows;
export const isHydrated = () => hydrated;
/** Fills the store with the college's real staff, classes, students, timetable and hostel beds. Nothing is kept in this browser. */
export const hydrateAcademics = (d: { staff: Staff[]; sections: SectionDef[]; students: Student[]; timetable: TimetableRow[] }) => {
  store.staff = d.staff; store.sections = d.sections; store.students = d.students;
  serverRows = d.timetable || [];
  serverHostel = new Map(d.students.map((s) => [s.id, { hostel: s.hostel, warden: s.warden }]));
  hydrated = true; stdCache = null; ttCache = null;
  allocateHostel();
  listeners.forEach((f) => f());
};
// The grid shows the live timetable; periods nobody has filled stay empty.
export const getTimetables = () => {
  if (ttCache) return ttCache;
  ttCache = new Map();
  allSections().forEach((sec) => ttCache!.set(sec.id, WEEKDAYS.map(() => Array.from({ length: 7 }, () => ({ subject: '' as SubjectName, staffId: '', room: '' })))));
  serverRows.forEach((r) => {
    const grid = ttCache!.get(r.sectionId);
    if (grid && r.day >= 0 && r.day < WEEKDAYS.length && r.period >= 1 && r.period <= 7) grid[r.day][r.period - 1] = { subject: r.subject, staffId: r.staffId, room: r.room, entryId: r.entryId };
  });
  return ttCache;
};
export const classSlots = SLOTS.filter((s) => s.kind === 'class');
export const staffWeekLoad = (staffId: string) => {
  const tt = getTimetables(); const grid: ({ sectionId: string; entryId?: number } | null)[][] = WEEKDAYS.map(() => Array(7).fill(null));
  tt.forEach((g, sid) => g.forEach((row, d) => row.forEach((c, p) => { if (c.staffId === staffId) grid[d][p] = { sectionId: sid, entryId: c.entryId }; })));
  return grid;
};

// ---------- hostel blocks (blueprint) ----------
export interface FloorDef { name: string; rooms: { label: string; share: number; id?: string }[] }
export interface BlockDef { id: string; name: string; gender: 'Male' | 'Female'; warden: { name: string; phone: string }; floors: FloorDef[]; shape: 'bar' | 'L' | 'U' }
// The hostels entered in Blueprint; filled by campuses.ts when they load from the server.
export const BLOCKS: BlockDef[] = [];
export const setBlocks = (list: BlockDef[]) => {
  BLOCKS.splice(0, BLOCKS.length, ...list);
  allocateHostel();
};
export const floorLabel = (i: number) => (i === 0 ? 'Ground Floor' : ordinal(i) + ' Floor');
export interface RoomDef { block: string; floorIdx: number; floor: string; no: number; label: string; share: number; id?: string }
export const blockRooms = (b: BlockDef): RoomDef[] => {
  const out: RoomDef[] = []; let n = 0;
  b.floors.forEach((f, fi) => f.rooms.forEach((r) => { n++; out.push({ block: b.id, floorIdx: fi, floor: f.name, no: n, label: r.label, share: r.share, id: r.id }); }));
  return out;
};
export const bedName = (share: number, i: number) => (share === 1 ? 'Single Cot' : i % 2 === 0 ? 'Bunk Lower Bed' : 'Bunk Upper Bed');
export const blockCapacity = (b: BlockDef) => blockRooms(b).reduce((a, r) => a + r.share, 0);

const allocateHostel = () => {
  const all = store.students;
  // With the server loaded, beds are what the server says (they follow each student's record).
  if (hydrated) { all.forEach((st) => { const h = serverHostel.get(st.id); st.hostel = h?.hostel || null; st.warden = h?.warden || null; }); return; }
  all.forEach((st) => { st.hostel = null; st.warden = null; });
  (['Male', 'Female'] as const).forEach((g) => {
    const queue = all.filter((st) => st.boarder && st.active && st.gender === g);
    const rooms = BLOCKS.filter((b) => b.gender === g).flatMap((b) => blockRooms(b).map((r) => ({ b, r })));
    let ri = 0, bi = 0;
    queue.forEach((st) => {
      while (ri < rooms.length && bi >= rooms[ri].r.share) { ri++; bi = 0; }
      if (ri >= rooms.length) return;
      const { b, r } = rooms[ri];
      st.hostel = { block: b.name, floor: r.floor, room: r.label, bed: bedName(r.share, bi) }; st.warden = b.warden; bi++;
    });
  });
};
export const hostelOccupants = (blockName: string) => allSections().flatMap((s) => getStudents(s.id)).filter((st) => st.hostel?.block === blockName);
export const allStudents = () => allSections().flatMap((s) => getStudents(s.id));
export const studentAvg = (() => {
  let cache: Map<string, number> | null = null;
  return (id: string) => {
    if (!cache) { cache = new Map(); allSections().forEach((s) => leaderboard(s.id).forEach((r) => cache!.set(r.st.id, r.avg))); }
    return cache.get(id) ?? 0;
  };
})();

// ---------- student daily attendance ----------
export const studentDayStatus = (id: string, d: Date): Status => {
  void id; void d;
  return 'H'; // no attendance has been recorded yet
};
export const studentMonthPct = (id: string) => {
  let p = 0, n = 0; const d = new Date();
  for (let i = 0; i < 30; i++) { const x = new Date(d); x.setDate(x.getDate() - i); const st = studentDayStatus(id, x); if (st === 'H') continue; n++; if (st === 'P') p++; }
  return pct(p, n);
};
export { iso as isoDate };
