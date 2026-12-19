// The admin Timetable screen: classes, saved versions, the live timetable, the workload and downloads.
// Everything is read from the Django API (see timetableApi.ts).
import React, { useEffect, useState } from 'react';
import { Bar, Card, Chip, Empty, GREEN, AMBER, RED, GroupIcon, PageHead, PickCard, StandardIcon } from './ui';
import { usePS } from './persist';
import { TimetableGenerator } from './TimetableGenerator';
import { VersionsCard } from './VersionsCard';
import { LeavePanel, WeekPicker, useWeekSubs } from './leave';
import { useAuth } from '../context/AuthContext';
import { ClassRow, EntryRow, GridClass, PeriodRow, VersionRow, getClasses, getEntries, getPeriods, getVersionEntries, getVersionGrid, getVersions, getWorkload, versionAction, Workload } from './timetableApi';

type Nav = { v: 'home' } | { v: 'gen' } | { v: 'std'; std: string } | { v: 'sec'; classId: number } | { v: 'faculty' } | { v: 'print'; mode: 'live' | 'daily' } | { v: 'ver'; id: number };

const STD_ORDER = ['11', '12', 'LT'];
const stdTitle = (std: string) => (std === 'LT' ? 'LT - Long Term' : `${std}th - Standard`);
const stdLabel = (std: string) => (std === 'LT' ? 'LT' : `${std}th`);
const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
const SHORT: Record<string, string> = { Monday: 'Mon', Tuesday: 'Tue', Wednesday: 'Wed', Thursday: 'Thu', Friday: 'Fri', Saturday: 'Sat' };
const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + m; };
const clock = (t: string) => { const [h, m] = t.split(':').map(Number); return `${String(h % 12 || 12).padStart(2, '0')}:${String(m).padStart(2, '0')} ${h >= 12 ? 'PM' : 'AM'}`; };

/** Loads with a reload() that re-runs the query. The old data stays on screen while it reloads. */
function useLoad<T>(fn: () => Promise<T>, deps: unknown[]) {
  const [version, setVersion] = useState(0);
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    setError(null);
    fn().then((d) => { if (live) setData(d); }).catch((e: Error) => { if (live) setError(e.message || 'Could not load'); });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, version]);
  return { data, error, reload: () => setVersion((v) => v + 1) };
}

/** Periods in order, with the breaks between them: a gap of 30 minutes or more is lunch, a shorter one is a tea break. */
const timeline = (periods: PeriodRow[]) => {
  const rows: { kind: 'period' | 'break'; period?: PeriodRow; label?: string; start?: string; end?: string }[] = [];
  periods.forEach((p, i) => {
    rows.push({ kind: 'period', period: p });
    const next = periods[i + 1];
    if (next && toMin(next.start) > toMin(p.end)) {
      const lunch = toMin(next.start) - toMin(p.end) >= 30;
      rows.push({ kind: 'break', label: lunch ? 'Lunch' : 'Tea Break', start: p.end, end: next.start });
    }
  });
  return rows;
};

const GRID_DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
// A grid cell: a block cell lists its block name and one line per subject with its teacher.
const gridText = (text: string) => {
  if (text.includes(':')) {
    const [label, ...lines] = text.split('\n');
    return (<><p className="font-semibold text-slate-900">{label}</p>{lines.map((l, i) => <p key={i} className="text-slate-700">{l}</p>)}</>);
  }
  const [subject, teacher] = text.split(' · ');
  return (<><p className="font-semibold text-slate-900">{subject}</p>{teacher && <p className="text-slate-500">{teacher}</p>}</>);
};

/** The generator's weekly grid for one class, as it was saved: the same columns, breaks and block cells. */
const SavedGrid: React.FC<{ classId: number; grid: GridClass }> = ({ classId, grid }) => (
  <div className="overflow-x-auto">
    <table className="w-full text-xs border-collapse">
      <thead>
        <tr className="bg-[#f3cfcf] text-slate-900">
          <th className="border border-slate-400 px-2 py-2 w-16">Day</th>
          {grid.slots.map((s) => s.kind === 'class'
            ? <th key={s.key} className="border border-slate-400 px-2 py-2">{s.label}<br /><span className="font-normal">{s.start} to {s.end}</span></th>
            : <th key={s.key} className="border border-slate-400 bg-slate-300 px-1 py-2 w-8 [writing-mode:vertical-rl]">{s.label}</th>)}
        </tr>
      </thead>
      <tbody>
        {GRID_DAYS.map((d) => (
          <tr key={d}>
            <th className="border border-slate-400 bg-[#fde3c8] px-2 py-2">{d}</th>
            {grid.slots.map((s) => s.kind !== 'class'
              ? <td key={s.key} className="border border-slate-400 bg-slate-300" />
              : <td key={s.key} className="border border-slate-400 px-2 py-2 align-top">
                  {grid.cells[`${d}|${classId}|${s.key}`] ? gridText(grid.cells[`${d}|${classId}|${s.key}`]) : <span className="text-slate-300">—</span>}
                </td>)}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const ClassTimetable: React.FC<{ classId: number; cls: ClassRow | undefined; onBack: () => void; onHome: () => void; std: string; versionId: number | null; gridId: number | null }> = ({ classId, cls, onBack, onHome, std, versionId, gridId }) => {
  const entries = useLoad(() => (versionId ? getVersionEntries(versionId, classId) : getEntries(classId)), [classId, versionId]);
  const [offset, setOffset] = useState(0);
  const week = useWeekSubs(0, offset);
  const periods = useLoad(() => getPeriods(), []);
  const savedGrid = useLoad<Record<string, GridClass> | null>(() => (gridId ? getVersionGrid(gridId) : Promise.resolve(null)), [gridId]);
  const classGrid = savedGrid.data?.[String(classId)];
  const [view, setView] = useState<'Week' | 'Day'>('Week');
  const [day, setDay] = useState('Monday');
  const title = cls?.name ?? 'Class';
  const placed = entries.data?.length ?? 0;
  const at = (d: string, p: number): EntryRow | undefined => entries.data?.find((e) => e.day_of_week === d && e.period_number === p);
  const rows = timeline(periods.data ?? []);
  if (classGrid) {
    return (
      <div className="space-y-5 max-w-7xl mx-auto">
        <PageHead title={`${title} timetable`} sub={`${cls?.stream ? `${cls.stream} - ` : ''}${cls?.section ?? ''} · generator grid`} onBack={onBack}
          crumbs={[{ label: 'Timetable', onClick: onHome }, { label: stdLabel(std), onClick: onBack }, { label: title }]}
          right={<button onClick={() => window.print()} className="print:hidden px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Download weekly (PDF)</button>} />
        <Card title={`Weekly time table · ${title}`}><SavedGrid classId={classId} grid={classGrid} /></Card>
      </div>
    );
  }
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <PageHead title={`${title} timetable`} sub={`${cls?.stream ? `${cls.stream} - ` : ''}${cls?.section ?? ''} · ${placed} periods placed`} onBack={onBack}
        crumbs={[{ label: 'Timetable', onClick: onHome }, { label: stdLabel(std), onClick: onBack }, { label: title }]}
        right={<button onClick={() => window.print()} className="print:hidden px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Download weekly (PDF)</button>} />
      {gridId && savedGrid.error && <p className="text-xs text-red-700 bg-red-50 rounded-xl px-3 py-2">Could not load the saved generator grid: {savedGrid.error}</p>}
      {gridId && savedGrid.data && !classGrid && <p className="text-xs text-amber-800 bg-[#fbf3e4] rounded-xl px-3 py-2">This timetable has no saved generator grid, so this view shows the database periods. Save it again from the generator to see the full layout.</p>}
      {(entries.error || periods.error) && <Empty text={`Could not load the timetable: ${entries.error || periods.error}`} />}
      <Card title="Class hours" right={
        <div className="flex gap-2 print:hidden items-center">{!versionId && <WeekPicker offset={offset} onChange={setOffset} />}{(['Week', 'Day'] as const).map((v) => <Chip key={v} active={view === v} onClick={() => setView(v)}>{v}</Chip>)}</div>}>
        {placed === 0 && entries.data && <Empty text="No timetable for this class yet. Allocate it in the timetable generator." />}
        {view === 'Day' && (
          <div className="flex flex-wrap gap-1.5 mb-3 print:hidden">{DAYS.map((d) => <Chip key={d} active={day === d} onClick={() => setDay(d)}>{SHORT[d]}</Chip>)}</div>
        )}
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
                <th className="py-2 pr-3 w-32">Time</th>
                {(view === 'Week' ? DAYS : [day]).map((d) => <th key={d} className="pr-3">{view === 'Week' ? SHORT[d] : d}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => r.kind === 'break' ? (
                <tr key={`b${i}`}><td colSpan={(view === 'Week' ? DAYS.length : 1) + 1} className="py-2 text-center text-xs font-semibold text-amber-800 bg-[#fbf3e4] rounded">{r.label} · {clock(r.start!)} – {clock(r.end!)}</td></tr>
              ) : (
                <tr key={`p${r.period!.number}`} className="border-t border-[#f7f3ee] align-top">
                  <td className="py-2 pr-3 text-xs text-slate-600 whitespace-nowrap"><b className="text-slate-900">{clock(r.period!.start)}</b><br />to {clock(r.period!.end)}</td>
                  {(view === 'Week' ? DAYS : [day]).map((d) => {
                    const e = at(d, r.period!.number);
                    const sub = e && !versionId ? week.forClass(String(classId), DAYS.indexOf(d), r.period!.number) : undefined;
                    return (
                      <td key={d} className="pr-3 py-1">
                        {e ? (
                          <div className={`rounded-xl border px-3 py-2 ${sub ? 'border-emerald-300 bg-emerald-50' : 'border-[#ece4da] bg-[#fff9f2]'}`}>
                            <p className="text-sm font-semibold text-slate-900">{e.subject_name}</p>
                            {sub ? <p className="text-[11px] text-emerald-800">{sub.substitute_name} <i>(substitute for {e.teacher_name})</i>{e.room_name ? ` · ${e.room_name}` : ''}</p> : <p className="text-[11px] text-slate-500">{e.teacher_name || 'No teacher'}{e.room_name ? ` · ${e.room_name}` : ''}</p>}
                          </div>
                        ) : <span className="text-xs text-slate-300">—</span>}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
};

/** Department workload for the whole college, from the live timetable. Shown on the Timetable and Faculty pages. */
const WorkloadCard: React.FC = () => {
  const workload = useLoad(() => getWorkload(50), []);
  const w = workload.data;
  return (
    <Card title="Department workload, whole college">
      {workload.error && <Empty text={`Could not load the workload: ${workload.error}`} />}
      {w && (
        <>
          <p className="text-sm text-slate-600 mb-4"><b className="text-slate-900">{w.total_periods}</b> periods and <b className="text-slate-900">{w.total_hours}</b> teaching hours in a normal week.</p>
          {w.rows.length === 0 && <Empty text="No timetable yet. Save one from the timetable generator to see the workload." />}
          {w.rows.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Department</th><th className="pr-3 text-right">Periods</th><th className="pr-3 text-right">Hours</th><th className="pr-3 text-right">Teachers</th><th className="pr-3 text-right">Periods per teacher</th><th className="pr-3 w-44">Share</th></tr></thead>
                <tbody>
                  {w.rows.map((r) => (
                    <tr key={r.department} className="border-t border-[#f7f3ee]">
                      <td className="py-2 pr-3 font-semibold text-slate-900">{r.department}</td>
                      <td className="pr-3 text-right">{r.periods}</td>
                      <td className="pr-3 text-right">{r.hours}</td>
                      <td className="pr-3 text-right">{r.teachers}</td>
                      <td className="pr-3 text-right">{r.periods_per_teacher}</td>
                      <td className="pr-3"><Bar value={r.share} color={r.share >= 90 ? RED : r.share >= 60 ? GREEN : AMBER} h="h-1.5" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </Card>
  );
};

/** A small logo for each subject: an icon for the common subjects, the script letter for the languages, initials otherwise. */
const SubjectLogo: React.FC<{ name: string }> = ({ name }) => {
  const box = 'h-11 w-11 rounded-xl flex items-center justify-center shrink-0 text-lg font-bold';
  const icon = (children: React.ReactNode) => (
    <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
  );
  if (/physics/i.test(name)) return <div className={`${box} bg-[#fbe3d3] text-[#b5561d]`}>{icon(<><circle cx="12" cy="12" r="1.8" /><ellipse cx="12" cy="12" rx="10" ry="4" /><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(60 12 12)" /><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(-60 12 12)" /></>)}</div>;
  if (/chemistry/i.test(name)) return <div className={`${box} bg-[#f9ead0] text-[#a86a10]`}>{icon(<><path d="M9 3h6" /><path d="M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3" /><path d="M7.5 15h9" /></>)}</div>;
  if (/math/i.test(name)) return <div className={`${box} bg-[#f6dcdc] text-[#a3161b]`}>T×</div>;
  if (/biology/i.test(name)) return <div className={`${box} bg-[#e3f0dc] text-[#3f7a2a]`}>{icon(<><path d="M4 20c0-9 6-14 16-16-1 10-6 16-15 16z" /><path d="M4 20l8-8" /></>)}</div>;
  if (/computer/i.test(name)) return <div className={`${box} bg-[#e4e8f7] text-[#3d4fa3]`}>{icon(<><rect x="3" y="4" width="18" height="12" rx="2" /><path d="M8 20h8M12 16v4" /><path d="M10 8l-2 2 2 2M14 8l2 2-2 2" /></>)}</div>;
  if (/english/i.test(name)) return <div className={`${box} bg-[#a3161b] text-white`}>Aa</div>;
  if (/kannada/i.test(name)) return <div className={`${box} bg-[#c8862f] text-white`}>ಕ</div>;
  if (/hindi/i.test(name)) return <div className={`${box} bg-[#8f1418] text-white`}>हि</div>;
  if (/sanskrit/i.test(name)) return <div className={`${box} bg-[#b95a3a] text-white`}>सं</div>;
  return <div className={`${box} bg-slate-200 text-slate-700`}>{name.slice(0, 2).toUpperCase()}</div>;
};

/** Faculty by subject. Tap a subject to see its teachers, the classes each takes, and each teacher's weekly grid for it. */
const FacultyTimetable: React.FC<{ classes: ClassRow[]; onBack: () => void }> = ({ classes, onBack }) => {
  const entries = useLoad(() => getEntries(), []);
  const periods = useLoad(() => getPeriods(), []);
  const [openSubject, setOpenSubject] = useState<string | null>(null);
  const rows = timeline(periods.data ?? []);
  const className = (id: number) => classes.find((c) => c.id === id)?.name ?? '';
  const all = entries.data ?? [];
  const bySubject = new Map<string, EntryRow[]>();
  all.forEach((e) => bySubject.set(e.subject_name, [...(bySubject.get(e.subject_name) ?? []), e]));
  const subjectNames = [...bySubject.keys()].sort((a, b) => a.localeCompare(b));
  const teacherCount = new Set(all.map((e) => e.teacher_name || 'Unassigned')).size;
  const subjectEntries = openSubject ? bySubject.get(openSubject) ?? [] : [];
  const teachersOf = new Map<string, EntryRow[]>();
  subjectEntries.forEach((e) => { const t = e.teacher_name || 'Unassigned'; teachersOf.set(t, [...(teachersOf.get(t) ?? []), e]); });
  const teacherList = [...teachersOf.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  const dist = new Map<string, { teacher: string; days: Record<string, number>; total: number }>();
  subjectEntries.forEach((e) => {
    const c = className(e.school_class);
    const row = dist.get(c) ?? { teacher: e.teacher_name || 'Unassigned', days: {}, total: 0 };
    row.days[e.day_of_week] = (row.days[e.day_of_week] ?? 0) + 1;
    row.total += 1;
    dist.set(c, row);
  });
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="print:hidden">
        <PageHead title="Faculty timetable" sub={`${teacherCount} teachers · live timetable`} onBack={onBack}
          right={<button onClick={() => window.print()} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Print / Save as PDF</button>} />
      </div>
      {(entries.error || periods.error) && <Empty text={`Could not load: ${entries.error || periods.error}`} />}
      {entries.data && subjectNames.length === 0 && <Empty text="No teachers in this timetable." />}
      <WorkloadCard />
      {subjectNames.length > 0 && (
        <Card title="Subjects · tap a subject to see its teachers and classes">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-3">
            {subjectNames.map((sub) => {
              const list = bySubject.get(sub) ?? [];
              const teachers = [...new Set(list.map((e) => e.teacher_name || 'Unassigned'))];
              const classCount = new Set(list.map((e) => e.school_class)).size;
              const open = openSubject === sub;
              return (
                <button key={sub} type="button" aria-expanded={open} onClick={() => setOpenSubject(open ? null : sub)}
                  className={`text-left rounded-xl border p-3 flex gap-3 items-start ${open ? 'border-[#a3161b] bg-[#fff9f2]' : 'border-[#ece4da] bg-white'}`}>
                  <SubjectLogo name={sub} />
                  <span className="min-w-0">
                    <span className="block font-bold text-slate-900">{sub}</span>
                    <span className="block text-xs text-slate-600 truncate">{teachers.join(', ')}</span>
                    <span className="block text-xs text-slate-500 mt-1">{classCount} classes · {list.length} periods a week</span>
                  </span>
                </button>
              );
            })}
          </div>
        </Card>
      )}
      {openSubject && (
        <Card title={`${openSubject} · teachers and classes`} right={<button onClick={() => setOpenSubject(null)} className="text-xs font-semibold text-slate-600">Close</button>}>
          <div className="flex items-center gap-3 mb-4">
            <SubjectLogo name={openSubject} />
            <p className="text-sm text-slate-600"><b className="text-slate-900">{subjectEntries.length}</b> periods a week · <b className="text-slate-900">{dist.size}</b> classes · <b className="text-slate-900">{teacherList.length}</b> teachers</p>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
                  <th className="py-2 pr-3">Class</th><th className="pr-3">Teacher</th>
                  {DAYS.map((d) => <th key={d} className="pr-3 text-center">{SHORT[d]}</th>)}
                  <th className="pr-3 text-right">Total</th>
                </tr>
              </thead>
              <tbody>
                {[...dist.entries()].sort((a, b) => a[0].localeCompare(b[0])).map(([c, r]) => (
                  <tr key={c} className="border-t border-[#f7f3ee]">
                    <td className="py-2 pr-3 font-semibold text-slate-900">{c}</td>
                    <td className="pr-3">{r.teacher}</td>
                    {DAYS.map((d) => <td key={d} className="pr-3 text-center">{r.days[d] ?? '—'}</td>)}
                    <td className="pr-3 text-right font-semibold">{r.total}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {teacherList.map(([t, mine]) => {
            const takes = new Map<string, number>();
            mine.forEach((e) => { const c = className(e.school_class); takes.set(c, (takes.get(c) ?? 0) + 1); });
            const at = (d: string, p: number) => mine.find((e) => e.day_of_week === d && e.period_number === p);
            return (
              <div key={t} className="mt-6 break-inside-avoid">
                <p className="font-semibold text-slate-900">{t} · {mine.length} periods a week</p>
                <p className="text-xs text-slate-600 mb-2">Takes: {[...takes.entries()].map(([c, n]) => `${c} (${n})`).join(', ')}</p>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]">
                        <th className="py-2 pr-3 w-32">Time</th>
                        {DAYS.map((d) => <th key={d} className="pr-3">{SHORT[d]}</th>)}
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map((r, i) => r.kind === 'break' ? (
                        <tr key={`b${i}`}><td colSpan={DAYS.length + 1} className="py-1 text-center text-xs font-semibold text-amber-800 bg-[#fbf3e4] rounded">{r.label} · {clock(r.start!)} – {clock(r.end!)}</td></tr>
                      ) : (
                        <tr key={`p${r.period!.number}`} className="border-t border-[#f7f3ee] align-top">
                          <td className="py-2 pr-3 text-xs text-slate-600 whitespace-nowrap"><b className="text-slate-900">{clock(r.period!.start)}</b><br />to {clock(r.period!.end)}</td>
                          {DAYS.map((d) => {
                            const e = at(d, r.period!.number);
                            return (
                              <td key={d} className="pr-3 py-1">
                                {e ? (
                                  <div className="rounded-lg border border-[#ece4da] bg-[#fff9f2] px-2 py-1.5">
                                    <p className="text-xs font-semibold text-slate-900">{className(e.school_class)}</p>
                                    <p className="text-[10px] text-slate-500">{e.room_name ?? ''}</p>
                                  </div>
                                ) : <span className="text-xs text-slate-300">—</span>}
                              </td>
                            );
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })}
        </Card>
      )}
    </div>
  );
};

/** Downloads and the whole-college Weekly/Daily views. They use the saved generator grid when it exists, otherwise the entry list. */
const PrintTimetable: React.FC<{ mode: 'live' | 'daily'; classes: ClassRow[]; onBack: () => void; versionId?: number | null; gridId?: number | null; title?: string; headerRight?: React.ReactNode }> = ({ mode, classes, onBack, versionId = null, gridId = null, title: heading, headerRight }) => {
  const entries = useLoad(() => (versionId ? getVersionEntries(versionId) : getEntries()), [versionId]);
  const periods = useLoad(() => getPeriods(), []);
  const savedGrid = useLoad<Record<string, GridClass> | null>(() => (gridId ? getVersionGrid(gridId) : Promise.resolve(null)), [gridId]);
  const [day, setDay] = useState('Monday');
  const rows = timeline(periods.data ?? []);
  const sorted = [...classes].sort((a, b) => (STD_ORDER.indexOf(a.standard) - STD_ORDER.indexOf(b.standard)) || a.name.localeCompare(b.name));
  const find = (classId: number, d: string, p: number) => (entries.data ?? []).find((e) => e.school_class === classId && e.day_of_week === d && e.period_number === p);
  const grids = savedGrid.data ?? {};
  const hasGrid = sorted.some((c) => grids[String(c.id)]);
  const gridSlots = Object.values(grids)[0]?.slots ?? [];
  const title = heading ?? (mode === 'live' ? 'Live timetable' : `Daily timetable · ${day}`);
  return (
    <div className="space-y-5 max-w-7xl mx-auto">
      <div className="print:hidden">
        <PageHead title={title} sub={`${sorted.length} classes · ${versionId ? 'saved timetable' : 'live timetable'}`} onBack={onBack}
          right={headerRight ?? <button onClick={() => window.print()} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Print / Save as PDF</button>} />
        {mode === 'daily' && <div className="flex flex-wrap gap-1.5 mt-3">{DAYS.map((d) => <Chip key={d} active={day === d} onClick={() => setDay(d)}>{SHORT[d]}</Chip>)}</div>}
      </div>
      {(entries.error || periods.error) && <Empty text={`Could not load: ${entries.error || periods.error}`} />}
      {savedGrid.error && <p className="text-xs text-red-700 bg-red-50 rounded-xl px-3 py-2">Could not load the saved generator grid: {savedGrid.error}</p>}
      {gridId && savedGrid.data && !hasGrid && <p className="text-xs text-amber-800 bg-[#fbf3e4] rounded-xl px-3 py-2">This timetable has no saved generator grid, so the database periods are shown. Save it again from the generator to see the full layout.</p>}
      {entries.data && entries.data.length === 0 && !hasGrid && <Empty text="No live timetable yet. Allocate and save one in the timetable generator." />}
      {mode === 'daily' && hasGrid && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="text-left text-slate-600 border-b border-[#f0ebe4]">
                <th className="py-2 pr-2 whitespace-nowrap">Time</th>
                {sorted.map((c) => <th key={c.id} className="py-2 pr-2 whitespace-nowrap">{c.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {gridSlots.map((s) => s.kind !== 'class' ? (
                <tr key={s.key}><td colSpan={sorted.length + 1} className="py-1 text-center font-semibold text-amber-800 bg-[#fbf3e4]">{s.label} · {s.start} – {s.end}</td></tr>
              ) : (
                <tr key={s.key} className="border-t border-[#f7f3ee] align-top">
                  <td className="py-1.5 pr-2 text-slate-600 whitespace-nowrap"><b className="text-slate-900">{s.label}</b><br />{s.start} to {s.end}</td>
                  {sorted.map((c) => {
                    const text = grids[String(c.id)]?.cells[`${SHORT[day]}|${c.id}|${s.key}`];
                    return <td key={c.id} className="py-1.5 pr-2">{text ? gridText(text) : <span className="text-slate-300">—</span>}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {mode === 'daily' && !hasGrid && entries.data && entries.data.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="text-left text-slate-600 border-b border-[#f0ebe4]">
                <th className="py-2 pr-2 whitespace-nowrap">Time</th>
                {sorted.map((c) => <th key={c.id} className="py-2 pr-2 whitespace-nowrap">{c.name}</th>)}
              </tr>
            </thead>
            <tbody>
              {rows.map((r, i) => r.kind === 'break' ? (
                <tr key={`b${i}`}><td colSpan={sorted.length + 1} className="py-1 text-center font-semibold text-amber-800 bg-[#fbf3e4]">{r.label} · {clock(r.start!)} – {clock(r.end!)}</td></tr>
              ) : (
                <tr key={`p${r.period!.number}`} className="border-t border-[#f7f3ee] align-top">
                  <td className="py-1.5 pr-2 text-slate-600 whitespace-nowrap"><b className="text-slate-900">{clock(r.period!.start)}</b> to {clock(r.period!.end)}</td>
                  {sorted.map((c) => {
                    const e = find(c.id, day, r.period!.number);
                    return <td key={c.id} className="py-1.5 pr-2">{e ? <><span className="font-semibold text-slate-900">{e.subject_name}</span><br /><span className="text-slate-500">{e.teacher_name || ''}</span></> : <span className="text-slate-300">—</span>}</td>;
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {mode === 'live' && sorted.map((c) => grids[String(c.id)] ? (
        <Card key={c.id} title={`${c.name}${c.stream ? ` · ${c.stream}` : ''} · ${c.section}`} className="break-inside-avoid">
          <SavedGrid classId={c.id} grid={grids[String(c.id)]} />
        </Card>
      ) : entries.data && entries.data.length > 0 ? (
        <Card key={c.id} title={`${c.name}${c.stream ? ` · ${c.stream}` : ''} · ${c.section}`} className="break-inside-avoid">
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="text-left text-slate-500 border-b border-[#f0ebe4]">
                  <th className="py-2 pr-2 w-28">Time</th>
                  {DAYS.map((d) => <th key={d} className="pr-2">{SHORT[d]}</th>)}
                </tr>
              </thead>
              <tbody>
                {rows.map((r, i) => r.kind === 'break' ? (
                  <tr key={`b${i}`}><td colSpan={DAYS.length + 1} className="py-1 text-center font-semibold text-amber-800 bg-[#fbf3e4]">{r.label} · {clock(r.start!)} – {clock(r.end!)}</td></tr>
                ) : (
                  <tr key={`p${r.period!.number}`} className="border-t border-[#f7f3ee] align-top">
                    <td className="py-1.5 pr-2 text-slate-600 whitespace-nowrap"><b className="text-slate-900">{clock(r.period!.start)}</b><br />to {clock(r.period!.end)}</td>
                    {DAYS.map((d) => {
                      const e = find(c.id, d, r.period!.number);
                      return <td key={d} className="pr-2 py-1">{e ? <><span className="font-semibold text-slate-900">{e.subject_name}</span><br /><span className="text-slate-500">{e.teacher_name || ''}</span></> : <span className="text-slate-300">—</span>}</td>;
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      ) : null)}
    </div>
  );
};

/** A saved timetable shown as the whole college: each class's week, or one day with all classes side by side. */
const VersionScreen: React.FC<{ versionId: number; label: string; isLive: boolean; lockedByOther: boolean; busy: boolean; classes: ClassRow[]; onBack: () => void; onTakeForce: () => void }> = ({ versionId, label, isLive, lockedByOther, busy, classes, onBack, onTakeForce }) => {
  const [mode, setMode] = useState<'live' | 'daily'>('live');
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 max-w-7xl mx-auto print:hidden">
        <Chip active={mode === 'live'} onClick={() => setMode('live')}>Weekly</Chip>
        <Chip active={mode === 'daily'} onClick={() => setMode('daily')}>Daily</Chip>
      </div>
      <PrintTimetable mode={mode} classes={classes} onBack={onBack} versionId={versionId} gridId={versionId} title={label || 'Saved timetable'}
        headerRight={
          <div className="flex flex-wrap gap-2 print:hidden">
            {!isLive && <button disabled={busy || lockedByOther} onClick={onTakeForce} title={lockedByOther ? 'Unfreeze the live timetable first' : undefined} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold disabled:opacity-40">Take it into force</button>}
            <button onClick={() => window.print()} className="px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700">Print / Save as PDF</button>
          </div>} />
    </div>
  );
};

export const TimetableAdmin: React.FC<{ onExit: () => void }> = ({ onExit }) => {
  const { user } = useAuth();
  const [nav, setNav] = usePS<Nav>('timetable-admin', 'nav', { v: 'home' });
  const classes = useLoad(() => getClasses(), []);
  const workload = useLoad(() => getWorkload(50), []);
  const versions = useLoad(() => getVersions(), []);
  const [viewVersion, setViewVersion] = usePS<number | null>('timetable-admin', 'viewVersion', null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState('');
  const home = () => setNav({ v: 'home' });
  const list = classes.data ?? [];
  const liveVersion: VersionRow | null = versions.data?.find((v) => v.is_live) ?? null;
  const shownVersion: VersionRow | null = viewVersion ? versions.data?.find((v) => v.id === viewVersion) ?? null : null;
  const frozen = !!liveVersion?.is_frozen;
  const lockedByOther = frozen && !!shownVersion && !shownVersion.is_live;
  const changed = () => { versions.reload(); workload.reload(); };
  const viewSaved = (id: number) => { setViewVersion(id); setNav({ v: 'ver', id }); };

  const takeForce = async (target: VersionRow | null) => {
    if (!target) return;
    setBusy(true);
    setNote('');
    try {
      await versionAction(target.id, 'activate');
      setViewVersion(null);
      setNote(`Now live: ${target.label}`);
      setNav({ v: 'home' });
      changed();
    } catch (e) {
      setNote((e as Error).message || 'Could not make this version live');
    } finally {
      setBusy(false);
    }
  };

  // Shown above the home, standard and class screens while a saved version is being viewed.
  const banner = viewVersion ? (
    <div className="text-xs text-amber-900 bg-[#fbf3e4] rounded-xl px-3 py-2 flex flex-wrap items-center justify-between gap-3">
      <span>Viewing <b>{shownVersion?.label || 'saved timetable'}</b>{shownVersion ? (shownVersion.is_live ? ' · this is the live timetable' : ' · not live yet') : ''}</span>
      <span className="flex gap-4 items-center">
        {shownVersion && !shownVersion.is_live && (
          <button disabled={busy || lockedByOther} onClick={() => takeForce(shownVersion)} title={lockedByOther ? 'Unfreeze the live timetable first' : undefined} className="font-semibold text-[#a3161b] disabled:opacity-40">Take it into force</button>
        )}
        <button onClick={() => setViewVersion(null)} className="font-semibold underline">Back to live</button>
      </span>
    </div>
  ) : null;

  if (nav.v === 'gen') return <TimetableGenerator onBack={home} onViewVersion={viewSaved} onPublished={changed} />;

  if (nav.v === 'ver') {
    const ver = versions.data?.find((v) => v.id === nav.id) ?? null;
    return (
      <VersionScreen versionId={nav.id} label={ver?.label ?? ''} isLive={!!ver?.is_live} lockedByOther={frozen && !!ver && !ver.is_live}
        busy={busy} classes={list} onBack={() => { setViewVersion(null); home(); }} onTakeForce={() => takeForce(ver)} />
    );
  }

  if (nav.v === 'sec') {
    const cls = list.find((c) => c.id === nav.classId);
    return (
      <div className="space-y-4">
        {banner}
        <ClassTimetable classId={nav.classId} cls={cls} std={cls?.standard ?? ''} versionId={viewVersion} gridId={viewVersion ?? liveVersion?.id ?? null} onBack={() => setNav({ v: 'std', std: cls?.standard ?? '' })} onHome={home} />
      </div>
    );
  }

  if (nav.v === 'faculty' && liveVersion) {
    return <FacultyTimetable classes={list} onBack={home} />;
  }

  if (nav.v === 'print') {
    return <PrintTimetable mode={nav.mode} classes={list} onBack={home} gridId={liveVersion?.id ?? null} />;
  }

  if (nav.v === 'std') {
    const inStd = list.filter((c) => c.standard === nav.std);
    return (
      <div className="space-y-6 max-w-7xl mx-auto">
        {banner}
        <PageHead title={stdTitle(nav.std)} sub="Choose a class" onBack={home} crumbs={[{ label: 'Timetable', onClick: home }, { label: stdLabel(nav.std) }]} />
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-4 gap-4">
          {inStd.map((c) => (
            <PickCard key={c.id} icon={<GroupIcon kind="section" />} title={c.name}
              lines={[c.stream ? `${c.stream} - ${c.section}` : c.section, `${c.student_count} students`]}
              onClick={() => setNav({ v: 'sec', classId: c.id })} />
          ))}
        </div>
        {inStd.length === 0 && <Empty text="No classes in this standard yet." />}
      </div>
    );
  }

  const w: Workload | null = workload.data;
  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <PageHead title="Timetable" sub={`Manchester PU College · ${list.length} sections`} onBack={onExit}
        right={
          <div className="flex flex-wrap gap-2 print:hidden">
            {frozen && <button onClick={() => setNav({ v: 'faculty' })} className="px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700">Faculty timetable</button>}
            <button onClick={() => setNav({ v: 'print', mode: 'live' })} disabled={!liveVersion} className="px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700 disabled:opacity-40">Download live timetable</button>
            <button onClick={() => setNav({ v: 'print', mode: 'daily' })} disabled={!liveVersion} className="px-4 py-2 rounded-xl border border-[#ded9cf] bg-white text-xs font-semibold text-slate-700 disabled:opacity-40">Daily timetable</button>
            <button onClick={() => setNav({ v: 'gen' })} className="px-4 py-2 rounded-xl bg-[#a3161b] text-white text-xs font-semibold">Timetable generator</button>
          </div>} />
      {banner}
      {note && <p className="text-xs text-slate-600">{note}</p>}
      {frozen && liveVersion && <p className="text-xs text-emerald-800 bg-emerald-50 rounded-xl px-3 py-2">Live and frozen: {liveVersion.label}. Unfreeze it to change the timetable.</p>}
      {classes.error && <Empty text={`Could not load classes: ${classes.error}`} />}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {STD_ORDER.map((std) => {
          const inStd = list.filter((c) => c.standard === std);
          if (inStd.length === 0) return null;
          return (
            <PickCard key={std} icon={<StandardIcon id={std} />} title={stdTitle(std)}
              lines={[`${inStd.length} Classes`, `${inStd.reduce((a, c) => a + (c.student_count ?? 0), 0)} Students`]}
              onClick={() => setNav({ v: 'std', std })} />
          );
        })}
      </div>
      <LeavePanel role={user?.role || ''} />
      <VersionsCard onView={viewSaved} onChanged={changed} />
      <Card title="Department workload, whole college">
        {workload.error && <Empty text={`Could not load the workload: ${workload.error}`} />}
        {w && (
          <>
            <p className="text-xs text-slate-500 mb-2">{liveVersion ? <>Based on the live timetable: <b className="text-slate-700">{liveVersion.label || 'Untitled timetable'}</b></> : 'No live timetable yet.'}</p>
            <p className="text-sm text-slate-600 mb-4"><b className="text-slate-900">{w.total_periods}</b> periods and <b className="text-slate-900">{w.total_hours}</b> teaching hours in a normal week.</p>
            {w.rows.length === 0 && <Empty text="No timetable yet. Save one from the timetable generator to see the workload." />}
            {w.rows.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead><tr className="text-left text-xs text-slate-500 border-b border-[#f0ebe4]"><th className="py-2 pr-3">Department</th><th className="pr-3 text-right">Periods</th><th className="pr-3 text-right">Hours</th><th className="pr-3 text-right">Teachers</th><th className="pr-3 text-right">Periods per teacher</th><th className="pr-3 w-44">Share</th></tr></thead>
                  <tbody>
                    {w.rows.map((r) => (
                      <tr key={r.department} className="border-t border-[#f7f3ee]">
                        <td className="py-2 pr-3 font-semibold text-slate-900">{r.department}</td>
                        <td className="pr-3 text-right">{r.periods}</td>
                        <td className="pr-3 text-right">{r.hours}</td>
                        <td className="pr-3 text-right">{r.teachers}</td>
                        <td className="pr-3 text-right">{r.periods_per_teacher}</td>
                        <td className="pr-3"><Bar value={r.share} color={r.share >= 90 ? RED : r.share >= 60 ? GREEN : AMBER} h="h-1.5" /></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </Card>
    </div>
  );
};
