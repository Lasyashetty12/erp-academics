import React, { useEffect, useMemo, useState } from 'react';
import { Card, Chip, Empty, PageHead } from './ui';
import { usePS } from './persist';
import { loadClassrooms } from './classrooms';
import { FacultyRow, getAllTeachers, ClassRow, GridClass, PlanSubject, PlanTeacher, PublishEntry, SavedCell, SectionSave, getClasses, getSectionPlan, getSectionTimetables, getVersionEntries, getVersionGrid, publishTimetable, saveSectionPlan, saveSectionTimetable } from './timetableApi';
import { VersionsCard } from './VersionsCard';
import { NumberInput } from '../components/NumberInput';

export interface GenSettings {
  days: string[]; start: string; end: string; periodMin: number;
  lunchStart: string; lunchMin: number; washroomMin: number; washroomCount: number; sectionIds: string[]; satPeriodMin?: number;
  /** The breaks of the day. Settings saved before this existed have none, and are read through legacyBreaks(). */
  breaks?: BreakDef[];
}
/** One break: its name, how long it lasts, and the period it comes after (several can share a period). */
export interface BreakDef { id: string; name: string; minutes: number; after: number }
export interface GenSlot { key: string; label: string; start: string; end: string; kind: 'class' | 'washroom' | 'lunch' | 'break'; min?: number }
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const KEY = 'mt-tt-blank';

const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return (h || 0) * 60 + (m || 0); };
const fmt = (m: number) => { const h = Math.floor(m / 60) % 24; const mm = m % 60; return `${String(h % 12 || 12).padStart(2, '0')}:${String(mm).padStart(2, '0')} ${h >= 12 ? 'PM' : 'AM'}`; };

const breakKind = (name: string): GenSlot['kind'] => (/lunch/i.test(name) ? 'lunch' : /washroom|toilet|restroom/i.test(name) ? 'washroom' : 'break');

// How many periods fit once every break is taken out of the day.
const periodsFor = (s: GenSettings, breakMinutes: number) =>
  Math.max(0, Math.floor((toMin(s.end) - toMin(s.start) - breakMinutes) / s.periodMin));

// The breaks older saved settings describe: numbered washroom breaks spread evenly between the periods, and
// one lunch break at its start time. Same positions as before, so a saved setup lays out exactly as it did.
export const legacyBreaks = (s: GenSettings): BreakDef[] => {
  const washCount = s.washroomMin > 0 ? Math.max(0, s.washroomCount ?? 3) : 0;
  const lunchLen = Math.max(0, s.lunchMin);
  const periods = periodsFor(s, lunchLen + washCount * s.washroomMin);
  if (periods === 0) return [];
  const out: BreakDef[] = [];
  for (let i = 1; i <= washCount; i++) out.push({ id: 'W' + i, name: `Washroom break ${i}`, minutes: s.washroomMin, after: Math.round((i * periods) / (washCount + 1)) });
  if (lunchLen > 0) out.push({ id: 'L', name: 'Lunch break', minutes: lunchLen, after: Math.max(1, Math.min(periods, Math.round((toMin(s.lunchStart) - toMin(s.start)) / s.periodMin))) });
  return out;
};
export const breaksOf = (s: GenSettings): BreakDef[] => s.breaks ?? legacyBreaks(s);

// Periods fill the day. Each break sits after the period it names (clamped to a period that exists),
// in the order listed when several share a period, and the periods that still fit are kept.
export const buildSlots = (s: GenSettings): GenSlot[] => {
  const list = breaksOf(s).map((b) => ({ ...b, minutes: Math.max(1, Math.round(b.minutes) || 1) }));
  const periods = periodsFor(s, list.reduce((n, b) => n + b.minutes, 0));
  if (periods === 0) return [];
  const out: GenSlot[] = [];
  let cur = toMin(s.start);
  const push = (slot: Pick<GenSlot, 'key' | 'label' | 'kind'>, len: number) => {
    out.push({ ...slot, start: fmt(cur), end: fmt(cur + len), min: len });
    cur += len;
  };
  for (let p = 1; p <= periods; p++) {
    push({ key: 'P' + p, label: `Period ${p}`, kind: 'class' }, s.periodMin);
    for (const b of list) if (Math.max(1, Math.min(periods, b.after)) === p) push({ key: b.id, label: b.name.trim() || 'Break', kind: breakKind(b.name) }, b.minutes);
  }
  return out;
};

// Saturday runs shorter periods: same order of periods and breaks, with each period cut to the Saturday length.
export const saturdaySlots = (s: GenSettings, slots: GenSlot[]): GenSlot[] => {
  const sat = s.satPeriodMin ?? 30; let cur = toMin(s.start);
  return slots.map((x) => {
    const len = x.kind === 'class' ? sat : x.min ?? (x.kind === 'lunch' ? s.lunchMin : s.washroomMin);
    const o = { ...x, start: fmt(cur), end: fmt(cur + len) }; cur += len; return o;
  });
};
const short = (t: string) => t.replace(/^0/, '').replace(' AM', '').replace(' PM', '');
const TONES = ['#fbd9bd', '#c9dcf0', '#d8e8c8', '#f1d3d6', '#f6e3a8', '#d9d2ec', '#cfe9e4'];

const DEFAULTS: GenSettings = { days: DAYS.slice(), start: '08:30', end: '15:30', periodMin: 50, lunchStart: '12:10', lunchMin: 50, washroomMin: 10, washroomCount: 3, sectionIds: [], satPeriodMin: 30 };
export const loadBlank = (): { settings: GenSettings; slots: GenSlot[]; at: string } | null => { try { const v = localStorage.getItem(KEY); return v ? JSON.parse(v) : null; } catch { return null; } };

interface Sec { id: string; classId: number; std: string; stream: string; section: string; title: string }
const STD_ORDER = ['11', '12', 'LT'];
const stdLabel = (std: string) => (std === 'LT' ? 'LT' : `${std}th`);
const toSec = (c: ClassRow): Sec => ({
  id: String(c.id), classId: c.id, std: c.standard, stream: c.stream, section: c.section,
  title: `${stdLabel(c.standard)} ${c.stream ? `${c.stream} - ` : ''}${c.section}`,
});

// Subjects that share one period slot. Every member of a block has the same periods per day/week.
const blockKey = (r: PlanSubject): string | null => {
  if (r.kind === 'language') return /english/i.test(r.name) ? null : 'kan-hin-san';
  return /computer|biology/i.test(r.name) ? 'cs-bio' : null;
};

// For one class: each subject's periods, and the track 1 and track 2 teachers who take it.
// Only the assigned teachers are listed; the dropdowns pick from the faculty table.
const SectionPanel: React.FC<{ section: Sec; days: number }> = ({ section, days }) => {
  const [plan, setPlan] = useState<PlanSubject[] | null>(null);
  const [draft, setDraft] = useState<Record<number, { periods: number; t1: string; t2: string }>>({});
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<Record<number, boolean>>({});
  const [expanded, setExpanded] = useState(false);
  const classId = section.classId;

  const load = () => {
    setError(null);
    getSectionPlan(classId)
      .then((rows) => {
        setPlan(rows);
        const perRow = (r: PlanSubject) => (r.kind === 'core' ? Math.round(r.weekly_periods / days) : r.weekly_periods);
        // A block takes the count of its first member, so all members start with the same number.
        const shared: Record<string, number> = {};
        rows.forEach((r) => { const k = blockKey(r); if (k && !(k in shared)) shared[k] = perRow(r); });
        setDraft(Object.fromEntries(rows.map((r) => {
          const k = blockKey(r);
          return [r.id, {
            periods: k ? shared[k] : perRow(r),
            t1: r.track1 ? String(r.track1.id) : '',
            t2: r.track2 ? String(r.track2.id) : '',
          }];
        })));
      })
      .catch((e: Error) => setError(e.message || 'Could not load the plan'));
  };
  useEffect(() => { setPlan(null); setNote(''); load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [classId]);

  const save = async () => {
    if (!plan) return;
    setBusy(true);
    try {
      const body = plan.map((r) => {
        const d = draft[r.id];
        return {
          subject: r.id,
          weekly_periods: r.kind === 'core' ? (d?.periods ?? 0) * days : (d?.periods ?? 0),
          track1_teacher: d?.t1 ? Number(d.t1) : null,
          track2_teacher: d?.t2 ? Number(d.t2) : null,
        };
      });
      await saveSectionPlan(classId, body);
      setNote('Saved');
      setExpanded(false);
      load();
    } catch (e) {
      setError((e as Error).message || 'Could not save');
    } finally {
      setBusy(false);
    }
  };

  const setField = (id: number, patch: Partial<{ periods: number; t1: string; t2: string }>) =>
    setDraft((d) => ({ ...d, [id]: { ...d[id], ...patch } }));

  // Changing the count of one block member changes every member of that block.
  const setPeriods = (r: PlanSubject, periods: number) => {
    const k = blockKey(r);
    setDraft((d) => {
      const next = { ...d, [r.id]: { ...d[r.id], periods } };
      if (k) plan?.forEach((x) => { if (blockKey(x) === k) next[x.id] = { ...d[x.id], periods }; });
      return next;
    });
  };

  return (
    <Card>
      <button type="button" aria-expanded={expanded} onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center justify-between gap-2 text-left">
        <h3 className="text-sm font-bold text-slate-900 font-heading">{section.title} · subjects and staff</h3>
        <span className="flex items-center gap-2 shrink-0">
          <span className="text-[11px] text-slate-500">live from faculty table</span>
          <span className={`text-slate-500 text-xs transition-transform ${expanded ? 'rotate-180' : ''}`}>▼</span>
        </span>
      </button>
      {expanded && (<div className="mt-3">
      {error && <p className="text-xs text-red-600 mb-2">{error}</p>}
      {!plan && !error && <Empty text="Loading subjects…" />}
      {plan && plan.length === 0 && <Empty text="No subjects for this class yet." />}
      {plan && plan.length > 0 && (
        <div className="space-y-3">
          {plan.map((r) => {
            const d = draft[r.id] ?? { periods: 0, t1: '', t2: '' };
            const isOpen = !!open[r.id];
            const field = 'w-full px-2 py-1.5 text-xs rounded-lg border border-[#ded9cf] bg-white';
            const taking = [r.track1 && `Track 1 ${r.track1.name}`, r.track2 && `Track 2 ${r.track2.name}`].filter(Boolean).join(' · ') || 'nobody assigned yet';
            return (
              <div key={r.id} className="rounded-xl border border-[#ece4da] bg-white">
                <button type="button" aria-expanded={isOpen} onClick={() => setOpen((o) => ({ ...o, [r.id]: !o[r.id] }))}
                  className="w-full flex items-center justify-between gap-3 px-3 py-2.5 text-left">
                  <span className="min-w-0">
                    <span className="block text-sm font-bold text-slate-900">
                      {r.name}
                      {r.kind === 'language' && <span className="ml-2 text-[10px] font-semibold text-[#2d5d8a] bg-[#eef4fb] rounded px-1.5 py-0.5">{/english/i.test(r.name) ? 'English block' : 'Kan / Hin / Sans block'}</span>}
                      {r.kind !== 'language' && /computer|biology/i.test(r.name) && <span className="ml-2 text-[10px] font-semibold text-[#2d5d8a] bg-[#eef4fb] rounded px-1.5 py-0.5">CS / Biology block</span>}
                    </span>
                    <span className="block text-[11px] text-slate-500 truncate">{taking}</span>
                  </span>
                  <span className="flex items-center gap-2 shrink-0">
                    <span className="text-[11px] text-slate-600">{r.kind === 'core' ? `${d.periods} per day · ${d.periods * days} / week` : `${d.periods} / week`}</span>
                    <span className={`text-slate-500 text-xs transition-transform ${isOpen ? 'rotate-180' : ''}`}>▼</span>
                  </span>
                </button>
                {isOpen && (
                  <div className="px-3 pb-3 pt-2 space-y-2 border-t border-[#ece4da]">
                    <div className="flex items-center justify-end">
                      <label className="text-[11px] text-slate-600 flex items-center gap-1.5">
                        {r.kind === 'core' ? 'periods per day' : 'periods per week'}
                        {blockKey(r) && <span className="text-slate-400">(same for the whole block)</span>}
                        <NumberInput type="number" min={0} max={r.kind === 'core' ? 7 : 10} value={d.periods}
                          onChange={(e) => setPeriods(r, Math.max(0, Math.min(r.kind === 'core' ? 7 : 10, Number(e.target.value) || 0)))}
                          className="w-16 px-2 py-1.5 text-sm rounded-lg border border-[#ded9cf] bg-white" />
                      </label>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      {(['t1', 't2'] as const).map((k, i) => (
                        <label key={k} className="text-[11px] text-slate-600">Track {i + 1}
                          <select value={d[k]} onChange={(e) => setField(r.id, { [k]: e.target.value } as Partial<{ t1: string; t2: string }>)} className={field}>
                            <option value="">Not assigned</option>
                            {r.faculty.map((t) => <option key={t.id} value={t.id}>{t.name} ({t.employee_code})</option>)}
                          </select>
                        </label>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
          <div className="flex items-center gap-3 pt-1">
            <button disabled={busy} onClick={save} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-sm font-semibold disabled:opacity-40">Save plan</button>
            {note && <span className="text-xs text-emerald-700">{note}</span>}
          </div>
        </div>
      )}
      </div>)}
    </Card>
  );
};

export interface AllocRow { rowId: string; std: string; subjects: PlanSubject[] }
export interface FixedCell { text: string; teacher: number | null }
export interface AllocResult { cells: Record<string, string>; teachers: Record<string, number>; subjects: Record<string, number>; placed: number; wanted: number }

const isLanguage = (s: PlanSubject) => s.kind === 'language';
// Kannada, Hindi and Sanskrit share one block; English is a block of its own.
const isBlockLanguage = (s: PlanSubject) => isLanguage(s) && !/english/i.test(s.name);
const isEnglish = (s: PlanSubject) => isLanguage(s) && /english/i.test(s.name);
const isCsBio = (s: PlanSubject) => /computer|biology/i.test(s.name);
const cellOf = (day: string, rowId: string, key: string) => `${day}|${rowId}|${key}`;
// Short names used in a block cell. A block lists only the subjects this class has faculty for.
const SHORT: Record<string, string> = { Kannada: 'K', Hindi: 'H', Sanskrit: 'S', Biology: 'Biology', 'Computer Science': 'CS' };
const shortOf = (name: string) => SHORT[name] ?? name;

/**
 * Fills the empty boxes of the blank timetable so each class is balanced for its students.
 *
 * Order of placement:
 *  1. Languages: every class of one standard takes its language in the same period, so students
 *     can split by the language they chose. A class gets at most one language a day.
 *  2. Computer Science and Biology: taken in the same period by the classes that have them.
 *  3. Other core subjects: spread over the days, never the same subject twice in a row, and each
 *     day's count matches the per-day number set for the subject.
 * A teacher is never placed in two classes in the same period. Frozen sections are passed in as
 * `fixed` and are kept as they are. Boxes that already have text are left alone.
 * Pure, so it can be tested without the page.
 */
export const allocateFaculty = (
  rows: AllocRow[],
  fixed: Record<string, FixedCell>,
  days: string[],
  classKeys: string[],
  existing: Record<string, string>,
): AllocResult => {
  const cells: Record<string, string> = {};
  const teachers: Record<string, number> = {};
  const subjectAt: Record<string, number> = {};
  const taken = new Set<string>();
  const busy = new Set<string>();          // teacherId|day|periodKey
  const dayCount = new Map<string, number>(); // rowId|day|subjectId
  const dayLang = new Set<string>();          // rowId|day, a language is already placed
  const left = new Map<string, Map<number, number>>();
  let placed = 0;
  let wanted = 0;

  // Every teacher who may take a subject: the two assigned tracks first, then the rest of the faculty
  // for that subject. Periods are then spread over this whole pool, not only the two assigned teachers.
  const poolOf = (s: PlanSubject): PlanTeacher[] => {
    const seen = new Set<number>();
    const out: PlanTeacher[] = [];
    for (const t of [s.track1, s.track2, ...(s.faculty ?? [])]) {
      if (t && !seen.has(t.id)) { seen.add(t.id); out.push(t); }
    }
    return out;
  };

  for (const [ck, f] of Object.entries(fixed)) {
    cells[ck] = f.text;
    taken.add(ck);
    if (f.teacher != null) busy.add(`${f.teacher}|${ck.split('|')[0]}|${ck.split('|')[2]}`);
  }
  for (const ck of Object.keys(existing)) if (existing[ck]) taken.add(ck);

  // A block period covers every member of its block at once, so a block is counted once, not once per member.
  const blockOf = (s: PlanSubject) => (isBlockLanguage(s) ? 'kan-hin-san' : isCsBio(s) ? 'cs-bio' : null);
  for (const r of rows) {
    const counts = new Map<number, number>();
    const blockWanted = new Map<string, number>();
    for (const s of r.subjects) {
      if (s.weekly_periods > 0 && poolOf(s).length > 0) {
        counts.set(s.id, s.weekly_periods);
        const b = blockOf(s);
        if (b) blockWanted.set(b, Math.max(blockWanted.get(b) ?? 0, s.weekly_periods));
        else wanted += s.weekly_periods;
      }
    }
    blockWanted.forEach((n) => { wanted += n; });
    left.set(r.rowId, counts);
  }

  const remaining = (rowId: string, id: number) => left.get(rowId)?.get(id) ?? 0;
  // How many sections already have a subject in each period, and whether the fill step is running.
  // The fill step prefers subjects no other section has in that period, so one subject is not repeated across sections.
  const slotUse = new Map<string, number>(); // day|periodKey|subject name (IDs differ per section, names do not)
  let spreading = false;
  const prevSubject = (rowId: string, day: string, key: string) => {
    const i = classKeys.indexOf(key);
    return i > 0 ? subjectAt[cellOf(day, rowId, classKeys[i - 1])] : undefined;
  };
  // Track 2 is optional. When it is set, periods are shared between the two so neither track carries more.
  const loadOf = new Map<string, number>(); // teacherId: periods given so far in all classes
  // The free teacher with the fewest periods so far. Ties go to an assigned track teacher, then by id.
  const pickTeacher = (s: PlanSubject, day: string, key: string): PlanTeacher | undefined => {
    const isTrack = (t: PlanTeacher) => t.id === s.track1?.id || t.id === s.track2?.id;
    const free = poolOf(s).filter((t) => !busy.has(`${t.id}|${day}|${key}`));
    return free.sort((a, b) => (loadOf.get(`${a.id}`) ?? 0) - (loadOf.get(`${b.id}`) ?? 0)
      || (isTrack(a) ? 0 : 1) - (isTrack(b) ? 0 : 1)
      || a.id - b.id)[0];
  };
  const teacherFor = (rowId: string, s: PlanSubject, day: string, key: string) => pickTeacher(s, day, key);

  // Strict rules keep the balance; the relaxed pass is only used for what the strict pass could not place.
  const allowed = (rowId: string, s: PlanSubject, day: string, key: string, strict: boolean) => {
    if (!strict) return true;
    const cap = isLanguage(s) ? 1 : Math.ceil(s.weekly_periods / days.length);
    if ((dayCount.get(`${rowId}|${day}|${s.id}`) ?? 0) >= cap) return false;
    if (isLanguage(s) && dayLang.has(`${rowId}|${day}`)) return false;
    return prevSubject(rowId, day, key) !== s.id;
  };

  const place = (r: AllocRow, s: PlanSubject, day: string, key: string): boolean => {
    const ck = cellOf(day, r.rowId, key);
    if (taken.has(ck)) return false;
    const t = teacherFor(r.rowId, s, day, key);
    if (!t) return false;
    loadOf.set(`${t.id}`, (loadOf.get(`${t.id}`) ?? 0) + 1);
    cells[ck] = `${s.name} · ${t.name}`;
    teachers[ck] = t.id;
    subjectAt[ck] = s.id;
    taken.add(ck);
    busy.add(`${t.id}|${day}|${key}`);
    left.get(r.rowId)!.set(s.id, remaining(r.rowId, s.id) - 1);
    const dk = `${r.rowId}|${day}|${s.id}`;
    dayCount.set(dk, (dayCount.get(dk) ?? 0) + 1);
    if (isLanguage(s)) dayLang.add(`${r.rowId}|${day}`);
    placed++;
    const su = `${day}|${key}|${s.name}`;
    slotUse.set(su, (slotUse.get(su) ?? 0) + 1);
    return true;
  };

  const candidates = (r: AllocRow, want: (s: PlanSubject) => boolean, day: string, key: string, strict: boolean) =>
    r.subjects
      .filter((s) => remaining(r.rowId, s.id) > 0 && want(s) && allowed(r.rowId, s, day, key, strict))
      .sort((a, b) => (spreading ? (slotUse.get(`${day}|${key}|${a.name}`) ?? 0) - (slotUse.get(`${day}|${key}|${b.name}`) ?? 0) : 0)
        || remaining(r.rowId, b.id) - remaining(r.rowId, a.id)
        || (dayCount.get(`${r.rowId}|${day}|${a.id}`) ?? 0) - (dayCount.get(`${r.rowId}|${day}|${b.id}`) ?? 0)
        || a.id - b.id);

  // Shared periods: one period in which every class of a standard takes the block subject it has.
  // Middle periods first, so a language sits between core subjects rather than at the start or end of the day.
  const middleOut = [...classKeys].sort((a, b) => Math.abs(classKeys.indexOf(a) - (classKeys.length - 1) / 2) - Math.abs(classKeys.indexOf(b) - (classKeys.length - 1) / 2));
  const blockPhase = (want: (s: PlanSubject) => boolean, strict: boolean, order: string[] = classKeys) => {
    const byStd = new Map<string, AllocRow[]>();
    rows.forEach((r) => byStd.set(r.std, [...(byStd.get(r.std) ?? []), r]));
    for (const group of byStd.values()) {
      for (const day of days) {
        for (const key of order) {
          for (const r of group) {
            if (taken.has(cellOf(day, r.rowId, key))) continue;
            for (const s of candidates(r, want, day, key, strict)) {
              if (teacherFor(r.rowId, s, day, key) && place(r, s, day, key)) break;
            }
          }
        }
      }
    }
  };

  // A block period for one standard. Each class in it takes one of its own block subjects, and every
  // block subject that class has faculty for is shown with its track teachers. A block cell with only
  // one subject shows that subject's own name. All of those teachers are blocked in that period.
  const blockCellPhase = (want: (s: PlanSubject) => boolean, strict: boolean, order: string[]) => {
    const byStd = new Map<string, AllocRow[]>();
    rows.forEach((r) => byStd.set(r.std, [...(byStd.get(r.std) ?? []), r]));
    for (const group of byStd.values()) {
      for (const day of days) {
        for (const key of order) {
          for (const r of group) {
            if (taken.has(cellOf(day, r.rowId, key))) continue;
            const members = r.subjects.filter((x) => want(x) && x.weekly_periods > 0 && poolOf(x).length > 0);
            if (members.length === 0) continue;
            // Every member gets this period, so each must still have periods to place and room for one more today.
            const fits = members.every((m) => remaining(r.rowId, m.id) > 0
              && (dayCount.get(`${r.rowId}|${day}|${m.id}`) ?? 0) < (isLanguage(m) ? 1 : Math.ceil(m.weekly_periods / days.length)));
            if (!fits) continue;
            // The block period goes to a member that has a track teacher, so the saved period has a teacher too.
            const target = candidates(r, want, day, key, strict).find((s) => members.some((m) => m.id === s.id));
            if (!target) continue;
            // One track teacher per member, the one with the fewest periods so far, and not busy.
            const picks: { member: PlanSubject; teacher: PlanTeacher }[] = [];
            let ok = true;
            for (const m of members) {
              const t = pickTeacher(m, day, key);
              if (!t) { ok = false; break; }
              picks.push({ member: m, teacher: t });
              busy.add(`${t.id}|${day}|${key}`);
            }
            if (!ok) {
              picks.forEach((p) => busy.delete(`${p.teacher.id}|${day}|${key}`));
              continue;
            }
            picks.forEach((p) => loadOf.set(`${p.teacher.id}`, (loadOf.get(`${p.teacher.id}`) ?? 0) + 1));
            const label = members.length === 1 ? members[0].name : members.map((m) => shortOf(m.name)).join('/');
            // Only the teacher picked for this period is shown, so no teacher appears in two cells at once.
            const faculty = picks.map((p) => `${shortOf(p.member.name)}: ${p.teacher.name}`);
            const ck = cellOf(day, r.rowId, key);
            cells[ck] = `${label}\n${faculty.join('\n')}`;
            subjectAt[ck] = target.id;
            const targetPick = picks.find((p) => p.member.id === target.id);
            if (targetPick) teachers[ck] = targetPick.teacher.id;
            taken.add(ck);
            for (const m of members) {
              left.get(r.rowId)!.set(m.id, remaining(r.rowId, m.id) - 1);
              const dk = `${r.rowId}|${day}|${m.id}`;
              dayCount.set(dk, (dayCount.get(dk) ?? 0) + 1);
            }
            if (isLanguage(target)) dayLang.add(`${r.rowId}|${day}`);
            placed++;
          }
        }
      }
    }
  };

  const fillPhase = (strict: boolean) => {
    for (const day of days) {
      for (const key of classKeys) {
        for (const r of rows) {
          if (taken.has(cellOf(day, r.rowId, key))) continue;
          // A block member is placed only in a block period when its class has the block (two or more members).
          const inBlock = (x: PlanSubject) => {
            const b = blockOf(x);
            return !!b && r.subjects.filter((y) => blockOf(y) === b && y.weekly_periods > 0 && poolOf(y).length > 0).length >= 2;
          };
          for (const s of candidates(r, (x) => (!strict || (!isLanguage(x) && !isCsBio(x))) && !inBlock(x), day, key, strict)) {
            if (place(r, s, day, key)) break;
          }
        }
      }
    }
  };

  blockCellPhase(isBlockLanguage, true, middleOut);
  blockPhase(isEnglish, true, middleOut);
  blockCellPhase(isCsBio, true, classKeys);
  spreading = true;
  fillPhase(true);
  blockCellPhase(isBlockLanguage, false, middleOut);
  blockPhase(isEnglish, false, middleOut);
  blockCellPhase(isCsBio, false, classKeys);
  fillPhase(false);
  spreading = false;

  // Repair: when a class still needs a period and its teacher is busy with another class, move that other
  // class's period to a free period of its own, then place this one. Block periods are never moved.
  const capOf = (s: PlanSubject) => (isLanguage(s) ? 1 : Math.ceil(s.weekly_periods / days.length));
  const moveHolder = (teacherId: number, day: string, key: string): boolean => {
    for (const r2 of rows) {
      const ck2 = cellOf(day, r2.rowId, key);
      if (!taken.has(ck2) || teachers[ck2] !== teacherId) continue;
      const s2 = r2.subjects.find((x) => x.id === subjectAt[ck2]);
      const t2 = s2 ? [s2.track1, s2.track2].find((t): t is PlanTeacher => !!t && t.id === teacherId) : undefined;
      if (!s2 || !t2 || isLanguage(s2) || isCsBio(s2)) return false;
      for (const d2 of days) {
        for (const k2 of classKeys) {
          if (d2 === day && k2 === key) continue;
          const ck3 = cellOf(d2, r2.rowId, k2);
          if (taken.has(ck3) || busy.has(`${t2.id}|${d2}|${k2}`)) continue;
          const j = classKeys.indexOf(k2);
          const neighbours = [classKeys[j - 1], classKeys[j + 1]].filter((k): k is string => !!k).map((k) => subjectAt[cellOf(d2, r2.rowId, k)]);
          if (neighbours.includes(s2.id)) continue;
          const dk2 = `${r2.rowId}|${d2}|${s2.id}`;
          if ((dayCount.get(dk2) ?? 0) >= capOf(s2)) continue;
          // Take the period out of its old slot and put it in the new one.
          delete cells[ck2]; delete teachers[ck2]; delete subjectAt[ck2];
          taken.delete(ck2);
          busy.delete(`${t2.id}|${day}|${key}`);
          dayCount.set(`${r2.rowId}|${day}|${s2.id}`, (dayCount.get(`${r2.rowId}|${day}|${s2.id}`) ?? 1) - 1);
          cells[ck3] = `${s2.name} · ${t2.name}`;
          teachers[ck3] = t2.id;
          subjectAt[ck3] = s2.id;
          taken.add(ck3);
          busy.add(`${t2.id}|${d2}|${k2}`);
          dayCount.set(dk2, (dayCount.get(dk2) ?? 0) + 1);
          return true;
        }
      }
      return false;
    }
    return false;
  };
  const repair = () => {
    for (let pass = 0; pass < 6; pass++) {
      let progress = false;
      for (const r of rows) {
        for (const day of days) {
          for (const key of classKeys) {
            if (taken.has(cellOf(day, r.rowId, key))) continue;
            for (const s of r.subjects) {
              if (isBlockLanguage(s) || isCsBio(s) || remaining(r.rowId, s.id) <= 0 || !allowed(r.rowId, s, day, key, false)) continue;
              if (!teacherFor(r.rowId, s, day, key)) {
                const holder = [s.track1, s.track2].find((t): t is PlanTeacher => !!t && busy.has(`${t.id}|${day}|${key}`));
                if (!holder || !moveHolder(holder.id, day, key)) continue;
              }
              if (place(r, s, day, key)) { progress = true; break; }
            }
          }
        }
      }
      if (!progress) break;
    }
  };
  repair();

  return { cells, teachers, subjects: subjectAt, placed, wanted };
};

export const TimetableGenerator: React.FC<{ onBack: () => void; onViewVersion?: (id: number) => void; onPublished?: () => void }> = ({ onBack, onViewVersion, onPublished }) => {
  const [classes, setClasses] = useState<ClassRow[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    getClasses().then((r) => { if (live) setClasses(r); }).catch((e: Error) => { if (live) setLoadError(e.message || 'Could not load classes'); });
    return () => { live = false; };
  }, []);
  const sections = useMemo(() => {
    const list = (classes ?? []).map(toSec);
    return list.sort((a, b) => STD_ORDER.indexOf(a.std) - STD_ORDER.indexOf(b.std) || a.stream.localeCompare(b.stream) || a.section.localeCompare(b.section));
  }, [classes]);

  const [cfg, setCfg] = usePS<GenSettings>('timetable', 'gen', { ...DEFAULTS });
  const [made, setMade] = useState(loadBlank());
  // Scrolling over a focused number box changes its value. Blur it on scroll so the number stays as typed.
  useEffect(() => {
    const onWheel = () => {
      const el = document.activeElement;
      if (el instanceof HTMLInputElement && el.type === 'number') el.blur();
    };
    window.addEventListener('wheel', onWheel, { passive: true });
    return () => window.removeEventListener('wheel', onWheel);
  }, []);
  const [day, setDay] = useState<string>('Mon');
  const [mode, setMode] = useState<'Day' | 'Week'>('Day');
  const [weekSec, setWeekSec] = useState('');
  const [cells, setCells] = usePS<Record<string, string>>('timetable', 'cells', {});
  const [rooms, setRooms] = usePS<Record<string, string>>('timetable', 'rooms', {});
  const set = (p: Partial<GenSettings>) => setCfg({ ...cfg, ...p });
  const preview = useMemo(() => buildSlots(cfg), [cfg]);
  const breakList = breaksOf(cfg);
  const periodCount = preview.filter((s) => s.kind === 'class').length;
  const selectedSections = sections.filter((x) => cfg.sectionIds.includes(x.id));
  const problems = [
    toMin(cfg.end) <= toMin(cfg.start) && 'College end time must be after the start time.',
    breakList.some((b) => !b.name.trim()) && 'Give every break a name.',
    breakList.some((b) => !(b.minutes >= 1 && b.minutes <= 120)) && 'Each break must last between 1 and 120 minutes.',
    preview.length === 0 && toMin(cfg.end) > toMin(cfg.start) && 'The breaks leave no room for a single period. Shorten them or the period length.',
    cfg.days.length === 0 && 'Pick at least one working day.',
    cfg.sectionIds.length === 0 && 'Pick at least one class.',
  ].filter(Boolean) as string[];
  // Load a saved version into the blank grid, so it can be changed there and saved as a new version.
  const editVersion = async (id: number) => {
    try {
      const [entries, savedGrid] = await Promise.all([getVersionEntries(id), getVersionGrid(id)]);
      const dayShort: Record<string, string> = { Monday: 'Mon', Tuesday: 'Tue', Wednesday: 'Wed', Thursday: 'Thu', Friday: 'Fri', Saturday: 'Sat' };
      const known = new Set(sections.map((x) => x.id));
      const ids = [...new Set(entries.map((e) => String(e.school_class)))].filter((x) => known.has(x));
      const nextCfg: GenSettings = { ...cfg, sectionIds: ids };
      const r = { settings: nextCfg, slots: buildSlots(nextCfg), at: new Date().toLocaleString() };
      const nc: Record<string, string> = {};
      const nt: Record<string, number> = {};
      const ns: Record<string, number> = {};
      let outside = 0;
      // The saved grid keeps the block layout (H/K/S and Biology/CS lines), so its cell text loads first.
      ids.forEach((rowId) => Object.entries(savedGrid[rowId]?.cells ?? {}).forEach(([k, text]) => { nc[k] = text; }));
      entries.forEach((e) => {
        const day = dayShort[e.day_of_week];
        const rowId = String(e.school_class);
        if (!day || !known.has(rowId)) return;
        const key = `P${e.period_number}`;
        if (!r.slots.some((x) => x.key === key)) { outside++; return; }
        const ck = cellOf(day, rowId, key);
        if (!nc[ck]) nc[ck] = e.teacher_name ? `${e.subject_name} · ${e.teacher_name}` : e.subject_name;
        if (e.teacher != null) nt[ck] = e.teacher;
        ns[ck] = e.subject;
      });
      try { localStorage.setItem(KEY, JSON.stringify(r)); } catch { /* ignore */ }
      setCfg(nextCfg);
      setCells(nc);
      setTeacherIds(nt);
      setSubjectIds(ns);
      setSaved({});
      setMade(r);
      setDay(cfg.days[0] || 'Mon');
      setAllocNote(`Loaded the saved timetable into the grid for editing. Change it, then save as a new version.${outside ? ` ${outside} period${outside === 1 ? '' : 's'} fall outside the current period count and were left out.` : ''}`);
    } catch (e) {
      setAllocNote((e as Error).message || 'Could not load that timetable');
    }
  };

  const generate = () => {
    const r = { settings: cfg, slots: buildSlots(cfg), at: new Date().toLocaleString() };
    try { localStorage.setItem(KEY, JSON.stringify(r)); } catch { /* ignore */ }
    // A new blank grid starts empty. Frozen copies stay in the saved history; Allocate fills the grid again.
    setCells({});
    setTeacherIds({});
    setSaved({});
    setSubjectIds({});
    setAllocNote('');
    setMade(r);
    setDay(cfg.days[0] || 'Mon');
  };
  const toggleSec = (id: string) => set({ sectionIds: cfg.sectionIds.includes(id) ? cfg.sectionIds.filter((i) => i !== id) : [...cfg.sectionIds, id] });
  const num = (k: 'periodMin' | 'lunchMin' | 'washroomMin' | 'washroomCount', label: string, min: number, max: number, step = 5) => (
    <label className="text-xs font-semibold text-slate-600">{label}
      <NumberInput type="number" min={min} max={max} step={step} value={cfg[k] ?? DEFAULTS[k]} onChange={(e) => set({ [k]: Math.max(min, Math.min(max, Number(e.target.value) || min)) } as Partial<GenSettings>)} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
    </label>
  );
  const time = (k: 'start' | 'end' | 'lunchStart', label: string) => (
    <label className="text-xs font-semibold text-slate-600">{label}
      <input type="time" value={cfg[k]} onChange={(e) => set({ [k]: e.target.value } as Partial<GenSettings>)} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
    </label>
  );
  // Edits write the whole list, so settings saved before breaks existed switch over on the first change.
  const setBreaks = (next: BreakDef[]) => set({ breaks: next });
  const setBreak = (id: string, p: Partial<BreakDef>) => setBreaks(breakList.map((b) => (b.id === id ? { ...b, ...p } : b)));
  const removeBreak = (id: string) => setBreaks(breakList.filter((b) => b.id !== id));
  const addBreak = (name: string, minutes: number) => {
    let n = breakList.length + 1;
    while (breakList.some((b) => b.id === 'B' + n)) n++;
    setBreaks([...breakList, { id: 'B' + n, name, minutes, after: Math.max(1, Math.min(Math.max(1, periodCount), Math.ceil(periodCount / 2))) }]);
  };
  const rowsFor = (ids: string[]) => ids.map((id) => sections.find((x) => x.id === id)).filter((x): x is Sec => !!x);
  const [allocating, setAllocating] = useState(false);
  const [allocNote, setAllocNote] = useState('');
  const [teacherIds, setTeacherIds] = usePS<Record<string, number>>('timetable', 'teacherIds', {});
  const [subjectIds, setSubjectIds] = usePS<Record<string, number>>('timetable', 'subjectIds', {});
  const [versionName, setVersionName] = useState('');
  const [versionTick, setVersionTick] = useState(0);
  const [saved, setSaved] = useState<Record<string, SectionSave>>({});
  const [saving, setSaving] = useState<string | null>(null);
  const [allTeachers, setAllTeachers] = useState<FacultyRow[]>([]);
  useEffect(() => { getAllTeachers().then(setAllTeachers).catch(() => { /* the dropdown stays empty */ }); }, []);
  const valueOf = (day: string, rowId: string, key: string) => cells[cellOf(day, rowId, key)] || '';
  // Every grid cell is a wrapping text area, so a subject name or a block's teacher lines are never cut off.
  // A block cell (it names faculty, so it contains ":") lists its subject lines left-aligned.
  const cellField = (value: string, onChange: (v: string) => void, label: string) => {
    const isBlock = value.includes(':');
    const lines = value.split('\n').length;
    return (
      <textarea aria-label={label} value={value} rows={isBlock ? lines : 3} onChange={(e) => onChange(e.target.value)}
        className={`w-full min-w-[120px] bg-transparent text-[11px] leading-snug px-2 py-1.5 outline-none focus:bg-[#fff6e0] resize-none whitespace-pre-wrap break-words ${isBlock ? 'text-left' : 'text-center'}`} />
    );
  };

  // Saved (frozen) sections of the selected classes, newest save for each.
  const selectedKey = made ? made.settings.sectionIds.join(',') : '';
  useEffect(() => {
    let live = true;
    const ids = rowsFor(made ? made.settings.sectionIds : []);
    Promise.all(ids.map(async (r) => [r.id, (await getSectionTimetables(r.classId))[0]] as const))
      .then((pairs) => {
        if (!live) return;
        const next: Record<string, SectionSave> = {};
        for (const [id, v] of pairs) if (v) next[id] = v;
        setSaved(next);
      })
      .catch(() => { /* the saved copies are optional on this screen */ });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedKey, sections.length]);

  const allocate = async () => {
    const current = made;
    if (!current) return;
    setAllocating(true);
    setAllocNote('');
    try {
      const rowsNow = rowsFor(current.settings.sectionIds);
      const inputs = await Promise.all(rowsNow.map(async (r) => ({ rowId: r.id, std: r.std, subjects: await getSectionPlan(r.classId) })));
      const fixed: Record<string, FixedCell> = {};
      const classKeys = current.slots.filter((x) => x.kind === 'class').map((x) => x.key);
      // Boxes typed by hand (text with no subject behind them) are kept. Every box the allocator filled
      // before is cleared and planned again, so a new run can use all the faculty for each subject.
      const manual = Object.fromEntries(Object.entries(cells).filter(([ck, text]) => !!text && subjectIds[ck] == null));
      const manualTeachers = Object.fromEntries(Object.entries(teacherIds).filter(([ck]) => ck in manual));
      const manualSubjects = Object.fromEntries(Object.entries(subjectIds).filter(([ck]) => ck in manual));
      const res = allocateFaculty(inputs, fixed, current.settings.days, classKeys, manual);
      setCells({ ...manual, ...res.cells });
      setTeacherIds({ ...manualTeachers, ...res.teachers });
      setSubjectIds({ ...manualSubjects, ...res.subjects });
      setAllocNote(`Allocated ${res.placed} of ${res.wanted} periods. ${res.wanted - res.placed} could not be placed without a teacher clash or a free box.`);
    } catch (e) {
      setAllocNote((e as Error).message || 'Could not allocate faculty');
    } finally {
      setAllocating(false);
    }
  };

  // Saves and freezes every section on the grid in one go. Sections already frozen are left as they are.
  // Save the whole college as one new version: it becomes the live timetable and is frozen.
  // Then each section's grid is saved too, so the section pages show exactly what was saved.
  const saveAll = async (rowsToSave: Sec[]) => {
    const current = made;
    if (!current) return;
    const dayFull: Record<string, string> = { Mon: 'Monday', Tue: 'Tuesday', Wed: 'Wednesday', Thu: 'Thursday', Fri: 'Friday', Sat: 'Saturday' };
    const entries: PublishEntry[] = [];
    const grid: Record<string, GridClass> = {};
    let skipped = 0;
    for (const r of rowsFor(current.settings.sectionIds)) {
      const classCells: Record<string, string> = {};
      for (const day of current.settings.days) {
        for (const x of current.slots) {
          const gk = cellOf(day, r.id, x.key);
          if (cells[gk]) classCells[gk] = cells[gk];
        }
      }
      grid[String(r.classId)] = { slots: current.slots, sat_slots: saturdaySlots(current.settings, current.slots), cells: classCells };
      for (const day of current.settings.days) {
        for (const x of current.slots) {
          if (x.kind !== 'class') continue;
          const ck = cellOf(day, r.id, x.key);
          if (!cells[ck]) continue;
          const subject = subjectIds[ck];
          const teacher = teacherIds[ck];
          if (!subject || !teacher) { skipped++; continue; }
          entries.push({ school_class: r.classId, subject, teacher, day_of_week: dayFull[day] ?? day, period_number: Number(x.key.slice(1)) });
        }
      }
    }
    if (entries.length === 0) { setAllocNote('Allocate faculty first, then save.'); return; }
    setSaving('all');
    try {
      const label = versionName.trim() || `Timetable ${new Date().toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}`;
      const version = await publishTimetable(label, entries, grid);
      const results: Record<string, SectionSave> = {};
      for (const r of rowsToSave) {
        const payload: Record<string, SavedCell> = {};
        for (const day of current.settings.days) {
          for (const x of current.slots) {
            if (x.kind !== 'class') continue;
            const ck = cellOf(day, r.id, x.key);
            if (cells[ck]) payload[ck] = { text: cells[ck], teacher: teacherIds[ck] ?? null };
          }
        }
        if (Object.keys(payload).length === 0) continue;
        results[r.id] = await saveSectionTimetable(r.classId, payload, r.title);
      }
      setSaved((p) => ({ ...p, ...results }));
      setVersionName('');
      setVersionTick((t) => t + 1);
      onPublished?.();
      setAllocNote(`Saved as "${version.label}" and frozen. It is now the live timetable.${skipped ? ` ${skipped} period${skipped === 1 ? '' : 's'} had no teacher and were left out.` : ''}`);
    } catch (e) {
      setAllocNote((e as Error).message || 'Could not save the timetable');
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHead title="Timetable generator" sub="Set the day, pick classes, then generate blank timetables. Subjects and faculty come from the database." onBack={onBack} />
      <VersionsCard onView={(id) => onViewVersion?.(id)} onEdit={editVersion} reloadKey={versionTick} />
      <Card title="Settings">
        <div className="space-y-4">


              <div><p className="text-xs font-semibold text-slate-600 mb-1.5">Working days</p><div className="flex flex-wrap gap-2">{DAYS.map((d) => <Chip key={d} active={cfg.days.includes(d)} onClick={() => set({ days: cfg.days.includes(d) ? cfg.days.filter((x) => x !== d) : DAYS.filter((x) => x === d || cfg.days.includes(x)) })}>{d}</Chip>)}</div></div>
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">{time('start', 'College starts')}{time('end', 'College ends')}{num('periodMin', 'Period length (minutes)', 20, 120)}<label className="text-xs font-semibold text-slate-600">Saturday period (minutes)<NumberInput type="number" min={20} max={120} step={5} value={cfg.satPeriodMin ?? 30} onChange={(e) => set({ satPeriodMin: Math.max(20, Math.min(120, Number(e.target.value) || 30)) })} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" /></label></div>
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <p className="text-xs font-semibold text-slate-600">Breaks in the day ({breakList.length})</p>
                  <div className="flex flex-wrap gap-1.5">
                    {[['Lunch', 30], ['Washroom', 10], ['Tea', 10], ['Snacks', 15]].map(([n, m]) => (
                      <button key={n} type="button" onClick={() => addBreak(String(n), Number(m))} className="text-[11px] font-semibold text-[#a3161b] border border-[#ecd0d0] rounded-lg px-2 py-1 hover:bg-[#fbeeee]">+ {n}</button>
                    ))}
                    <button type="button" onClick={() => addBreak('', 10)} className="text-[11px] font-semibold text-slate-600 border border-[#ded9cf] rounded-lg px-2 py-1">+ Other</button>
                  </div>
                </div>
                {breakList.length === 0 && <p className="text-[11px] text-slate-500">No breaks. Add one above.</p>}
                <div className="space-y-2">
                  {breakList.map((b) => (
                    <div key={b.id} className="grid grid-cols-12 gap-2 items-end">
                      <label className="col-span-12 sm:col-span-5 text-[11px] font-semibold text-slate-600">Name
                        <input value={b.name} placeholder="e.g. Lunch break" onChange={(e) => setBreak(b.id, { name: e.target.value })} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
                      </label>
                      <label className="col-span-5 sm:col-span-3 text-[11px] font-semibold text-slate-600">Minutes
                        <NumberInput type="number" min={1} max={120} step={5} value={b.minutes} onChange={(e) => setBreak(b.id, { minutes: Math.max(1, Math.min(120, Number(e.target.value) || 1)) })} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
                      </label>
                      <label className="col-span-5 sm:col-span-3 text-[11px] font-semibold text-slate-600">After period
                        <NumberInput type="number" min={1} max={Math.max(1, periodCount)} step={1} value={b.after} onChange={(e) => setBreak(b.id, { after: Math.max(1, Math.min(Math.max(1, periodCount), Number(e.target.value) || 1)) })} className="mt-1 w-full px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
                      </label>
                      <button type="button" aria-label={`Remove ${b.name || 'break'}`} onClick={() => removeBreak(b.id)} className="col-span-2 sm:col-span-1 h-[38px] rounded-xl border border-[#ecd0d0] text-[#a3161b] text-sm font-bold">×</button>
                    </div>
                  ))}
                </div>
              </div>
              <p className="text-[11px] text-slate-500">A break goes after the period you pick. The number of periods adjusts to the time the breaks take.</p>
        </div>
      </Card>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-start">
          <Card title="Classes" right={<div className="flex gap-2"><button onClick={() => set({ sectionIds: sections.map((x) => x.id) })} className="text-[11px] font-semibold text-[#a3161b]">All</button><button onClick={() => set({ sectionIds: [] })} className="text-[11px] font-semibold text-slate-500">None</button></div>}>
            {loadError && <p className="text-xs text-red-600">{loadError}</p>}
            {!classes && !loadError && <Empty text="Loading classes…" />}
            {classes && sections.length === 0 && <Empty text="No classes yet. Add them in Classes or seed test data." />}
            {STD_ORDER.map((std) => {
              const list = sections.filter((x) => x.std === std);
              if (list.length === 0) return null;
              return (
                <div key={std} className="flex flex-wrap gap-1.5 mb-2 items-center"><span className="text-[11px] text-slate-500 w-14">{stdLabel(std)}</span>
                  {list.map((x) => <Chip key={x.id} active={cfg.sectionIds.includes(x.id)} onClick={() => toggleSec(x.id)}>{x.stream ? `${x.stream} - ${x.section}` : x.section}</Chip>)}
                </div>
              );
            })}
          </Card>
        <div className="space-y-6">
          {selectedSections.length === 0
            ? <Card title="Subjects and staff"><Empty text="Select one or more classes on the left to see their subjects and the staff taking them." /></Card>
            : selectedSections.map((x) => <SectionPanel key={x.id} section={x} days={cfg.days.length || 1} />)}
        </div>
      </div>
          <Card title="Day plan from these settings" right={<span className="text-xs text-slate-500">{periodCount} periods · {breakList.length} {breakList.length === 1 ? 'break' : 'breaks'} a day</span>}>
            <div className="flex flex-wrap gap-2">{preview.map((s) => <span key={s.key} className={`px-3 py-1.5 rounded-xl text-xs border ${s.kind === 'class' ? 'bg-white border-[#ece4da] text-slate-700' : s.kind === 'lunch' ? 'bg-[#fbf3e4] border-[#e7d3b0] text-[#8a5a14]' : 'bg-[#eef4fb] border-[#c9dcf0] text-[#2d5d8a]'}`}><b>{s.label}</b> {s.start} - {s.end}</span>)}</div>
            {problems.length > 0 && <ul className="mt-3 text-xs text-red-600 space-y-0.5">{problems.map((p) => <li key={p}>{p}</li>)}</ul>}
            <button disabled={problems.length > 0} onClick={generate} className="mt-4 px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-sm font-semibold disabled:opacity-40">Generate blank timetable</button>
          </Card>
      {made && (() => {
        const rows = rowsFor(made.settings.sectionIds);
        if (rows.length === 0) return <Empty text="Pick classes and generate the timetable again." />;
        const regular = made.slots;
        const satur = saturdaySlots(made.settings, regular);
        const isSat = day === 'Sat';
        const shown = isSat ? satur : regular;
        const stds = [...new Set(rows.map((r) => r.std))];
        const classrooms = loadClassrooms();
        const weekRow = rows.find((r) => r.id === weekSec) || rows[0];
        const roomOf = (id: string, i: number) => rooms[id] ?? classrooms[i]?.name ?? '';
        const th = 'border border-slate-400 px-1 py-1 text-[11px] font-bold text-center align-middle';
        return (
          <Card title="Blank timetable" right={
            <div className="flex items-center gap-3 flex-wrap justify-end">
              <span className="text-xs text-slate-500">Generated {made.at} · click any box to type a subject or teacher</span>
              <button onClick={allocate} disabled={allocating} className="px-3 py-1.5 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">{allocating ? 'Allocating…' : 'Allocate faculty'}</button>
            </div>}>
            {allocNote && <p className="text-xs text-slate-600 mb-2">{allocNote}</p>}
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 mb-3">
              <div role="tablist" aria-label="Timetable view" className="inline-flex rounded-xl border border-[#ded9cf] bg-white p-0.5">
                {(['Day', 'Week'] as const).map((m) => <button key={m} role="tab" aria-selected={mode === m} onClick={() => setMode(m)} className={`px-4 py-1.5 rounded-lg text-xs font-bold transition ${mode === m ? 'bg-[#a3161b] text-white' : 'text-slate-600 hover:text-[#a3161b]'}`}>{m}</button>)}
              </div>
              {mode === 'Day'
                ? <div className="flex flex-wrap gap-1.5">{made.settings.days.map((d) => <Chip key={d} active={day === d} onClick={() => setDay(d)}>{d}</Chip>)}</div>
                : <div className="flex flex-wrap gap-1.5">{rows.map((r) => <Chip key={r.id} active={weekRow.id === r.id} onClick={() => setWeekSec(r.id)}>{r.title}</Chip>)}</div>}
            </div>
            {mode === 'Week' ? (
              <div className="overflow-x-auto rounded-lg border border-slate-400 bg-white">
                <div className="bg-slate-200 text-center font-heading font-black text-lg py-1.5 border-b border-slate-400">WEEKLY TIME TABLE · {weekRow.title.toUpperCase()}</div>
                <table className="border-collapse text-xs min-w-[900px] w-full">
                  <thead>
                    <tr>
                      <th className={`${th} bg-[#fde3c8] w-20`}>DAY</th>
                      {regular.map((x) => <th key={x.key} className={`${th} ${x.kind === 'class' ? 'bg-[#f3cfcf]' : 'bg-slate-300 w-8'}`}>{x.kind === 'class' ? <>{x.label}<span className="block font-medium text-slate-600">{short(x.start)} to {short(x.end)}</span></> : <span className="[writing-mode:vertical-rl] mx-auto">{x.label}</span>}</th>)}
                    </tr>
                  </thead>
                  <tbody>
                    {made.settings.days.map((d) => (
                      <tr key={d}>
                        <td className="border border-slate-400 px-2 py-2 font-bold bg-[#fde3c8] text-center">{d}{d === 'Sat' && <span className="block text-[10px] font-medium text-slate-600">{made.settings.satPeriodMin ?? 30} min periods</span>}</td>
                        {regular.map((x) => x.kind !== 'class'
                          ? <td key={x.key} className="border border-slate-400 bg-slate-300" />
                          : <td key={x.key} className="border border-slate-400 p-0">{cellField(valueOf(d, weekRow.id, x.key), (v) => setCells((p) => ({ ...p, [`${d}|${weekRow.id}|${x.key}`]: v })), `${d} ${x.label}`)}</td>)}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="overflow-x-auto rounded-lg border border-slate-400 bg-white">
                <div className="bg-slate-200 text-center font-heading font-black text-lg py-1.5 border-b border-slate-400">TIME TABLE UPDATED ON {new Date().toLocaleDateString('en-GB')} · {isSat ? 'SATURDAY' : day.toUpperCase()}</div>
                <table className="border-collapse text-xs min-w-[980px] w-full">
                  <thead>
                    <tr>
                      <th rowSpan={2} className={`${th} bg-[#fde3c8] w-24`}>{made.settings.periodMin}MIN<br />(REGULAR)<br /><span className="font-semibold">{made.settings.satPeriodMin ?? 30}MIN<br />(SATURDAY)</span></th>
                      <th rowSpan={2} className={`${th} bg-[#e6efd3] w-20`}>ROOM NO</th>
                      {regular.map((x) => <th key={x.key} className={`${th} ${x.kind === 'class' ? 'bg-[#f3cfcf]' : 'bg-slate-300 w-8'} ${isSat ? 'font-medium text-slate-500' : ''}`}>{x.kind === 'class' ? `${short(x.start)} to ${short(x.end)}` : <span className="[writing-mode:vertical-rl] mx-auto">{x.label}</span>}</th>)}
                    </tr>
                    <tr>{satur.map((x) => <th key={x.key} className={`${th} ${x.kind === 'class' ? 'bg-[#f7e0e0]' : 'bg-slate-300'} ${isSat ? '' : 'font-medium text-slate-500'}`}>{x.kind === 'class' ? `${short(x.start)} to ${short(x.end)}` : ''}</th>)}</tr>
                  </thead>
                  <tbody>
                    {rows.map((r, i) => {
                      const tone = TONES[stds.indexOf(r.std) % TONES.length];
                      return (
                        <tr key={r.id}>
                          <td className="border border-slate-400 px-2 py-1.5 font-bold text-[13px] text-slate-900 whitespace-nowrap" style={{ background: tone }}>
                          {r.title}
                          <div className="mt-1 font-normal text-[10px]">
                            {saved[r.id] && <span className="text-emerald-800">Frozen · {new Date(saved[r.id].created_at).toLocaleString('en-IN', { dateStyle: 'short', timeStyle: 'short' })}</span>}
                          </div>
                        </td>
                          <td className="border border-slate-400 p-0 bg-[#eef3e3]"><input aria-label={`Room for ${r.title}`} value={roomOf(r.id, i)} onChange={(e) => setRooms((p) => ({ ...p, [r.id]: e.target.value }))} className="w-full bg-transparent text-center text-[11px] font-bold px-1 py-2 outline-none focus:bg-white" /></td>
                          {(() => {
                            // A block cell (it names faculty, so it contains ":") repeats across adjacent periods; show it once, spanning them.
                            const cellsOut: React.ReactElement[] = [];
                            for (let i = 0; i < shown.length;) {
                              const x = shown[i];
                              if (x.kind !== 'class') { cellsOut.push(<td key={x.key} className="border border-slate-400 bg-slate-300" />); i++; continue; }
                              const text = valueOf(day, r.id, x.key);
                              let span = 1;
                              if (text.includes(':')) {
                                while (i + span < shown.length && shown[i + span].kind === 'class' && valueOf(day, r.id, shown[i + span].key) === text) span++;
                              }
                              const keys = shown.slice(i, i + span).map((k) => `${day}|${r.id}|${k.key}`);
                              cellsOut.push(
                                <td key={x.key} colSpan={span} className="border border-slate-400 p-0">
                                  {cellField(text, (v) => setCells((p) => { const next = { ...p }; keys.forEach((k) => { next[k] = v; }); return next; }), `${r.title} ${x.label}`)}
                                  {subjectIds[keys[0]] != null && !text.includes(':') && (() => {
                                    const subjectName = text.split(' · ')[0];
                                    const deptOf = (t: FacultyRow) => t.department.replace(/ Department$/, '');
                                    const same = allTeachers.filter((t) => deptOf(t) === subjectName);
                                    const others = allTeachers.filter((t) => deptOf(t) !== subjectName);
                                    const opt = (t: FacultyRow) => <option key={t.id} value={t.id}>{t.full_name} ({t.employee_code})</option>;
                                    return (
                                      <select aria-label={`Faculty for ${r.title} ${x.label}`} value={teacherIds[keys[0]] ?? ''}
                                        onChange={(e) => {
                                          const t = allTeachers.find((y) => String(y.id) === e.target.value);
                                          if (!t) return;
                                          setCells((p) => { const next = { ...p }; keys.forEach((k) => { next[k] = `${subjectName} · ${t.full_name}`; }); return next; });
                                          setTeacherIds((p) => { const next = { ...p }; keys.forEach((k) => { next[k] = t.id; }); return next; });
                                        }}
                                        className="w-full border-t border-slate-300 bg-white/70 text-[10px] px-1 py-1 outline-none">
                                        {teacherIds[keys[0]] == null && <option value="">Choose faculty</option>}
                                        <optgroup label={`${subjectName} faculty`}>{same.map(opt)}</optgroup>
                                        {others.length > 0 && <optgroup label="Other departments">{others.map(opt)}</optgroup>}
                                      </select>
                                    );
                                  })()}
                                </td>
                              );
                              i += span;
                            }
                            return cellsOut;
                          })()}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            <p className="text-[11px] text-slate-500 mt-2">Grey columns are the breaks, in the order they fall. The top time row is the regular day, the second row is Saturday.</p>
            <div className="mt-4 flex flex-wrap items-center justify-end gap-3">
              <input value={versionName} onChange={(e) => setVersionName(e.target.value)} maxLength={120} placeholder="Name this timetable"
                className="w-full sm:w-64 px-3 py-2 text-sm rounded-xl border border-[#ded9cf] bg-white" />
              <button type="button" onClick={() => saveAll(rows)} disabled={saving !== null || !Object.keys(cells).some((k) => cells[k])}
                className="px-5 py-2.5 rounded-xl bg-[#a3161b] text-white text-sm font-semibold disabled:opacity-40">
                {saving === 'all' ? 'Saving…' : 'Save as version and freeze'}
              </button>
            </div>
          </Card>
        );
      })()}
    </div>
  );
};
